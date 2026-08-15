/* agent.c
 * Thin orchestrator. Loads replies from JSON. Calls external tools.
 * Compile: gcc agent.c cJSON.c -o agent -lcurl -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <ctype.h>
#include <time.h>
#include <unistd.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/wait.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <curl/curl.h>
#include "cJSON.h"
#include "llm_config.h"

#define BASE_DIR         "/home/Standard/ollama_agent"
#define QUEUE_DIR        BASE_DIR "/queue"
#define INBOX_PATH       QUEUE_DIR "/telegram_inbox.jsonl"
#define OUTBOX_PATH      QUEUE_DIR "/telegram_outbox.jsonl"
#define STATE_PATH       BASE_DIR "/interpreter_state.json"
#define PID_FILE         "/tmp/ollama_agent_pids/agent_runner.pid"
#define NOTES_PATH       BASE_DIR "/notes.txt"
#define MEMORY_PATH      BASE_DIR "/memory/watson_memory.txt"
#define DEBUG_LOG_PATH   BASE_DIR "/logs/watson_debug.log"
#define LLM_RATE_PATH    BASE_DIR "/llm_last_call.txt"
#define REPLY_JSON_PATH  BASE_DIR "/reply_options.json"
#define SYSTEM_PROMPT    "You are Watson."

#define MEMORY_MAX_CHARS         7500
#define LLM_MIN_INTERVAL_DEFAULT 120
#define MAX_PER_RUN_DEFAULT      1

static volatile int keep_running = 1;
static cJSON *reply_db = NULL;

/* ---------- Prototypes ---------- */
static void log_msg(const char *fmt, ...);
static void ensure_parent(const char *path);

/* LLM */
static char *generate(const char *prompt, const char *model_override);

/* Watson */
static char *watson_select_reply(const char *user_text, const char *intent,
                                 const char *context, int *option_num);

/* Functions / Tools */
static char *detect_function(const char *text);
static char *execute_function(const char *func_name, cJSON *context);
static char *run_external(const char *cmd, char *const argv[],
                          const char *env_key, const char *env_val);

/* Memory */
static char *shorten(const char *text, int max_chars);
static void  append_debug(const char *user_text, const char *full_reply);
static char *load_memory(void);
static void  update_memory(const char *user_text, const char *short_reply);

/* JSONL / State */
static cJSON *read_jsonl(const char *path);
static void   append_jsonl(const char *path, cJSON *rec);
static cJSON *load_state(void);
static void   save_state(cJSON *state);

/* Interpreter */
static cJSON *process_message(cJSON *msg);
static int    process_inbox_to_outbox(int max_items);

/* ---------- Utilities ---------- */
static void log_msg(const char *fmt, ...)
{
    time_t now = time(NULL);
    struct tm *tm = localtime(&now);
    char ts[32];
    strftime(ts, sizeof(ts), "%Y-%m-%d %H:%M:%S", tm);
    fprintf(stderr, "[%s] ", ts);
    va_list ap;
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fprintf(stderr, "\n");
}

static void ensure_parent(const char *path)
{
    char tmp[512];
    strncpy(tmp, path, sizeof(tmp) - 1);
    tmp[sizeof(tmp) - 1] = '\0';
    char *last_slash = strrchr(tmp, '/');
    if (last_slash) {
        *last_slash = '\0';
        mkdir(tmp, 0755);
    }
}

/* ---------- LLM Client ---------- */
struct MemChunk {
    char  *memory;
    size_t size;
};

static size_t write_mem_cb(void *contents, size_t size, size_t nmemb, void *userp)
{
    size_t rs = size * nmemb;
    struct MemChunk *mem = (struct MemChunk *)userp;
    char *ptr = realloc(mem->memory, mem->size + rs + 1);
    if (!ptr) return 0;
    mem->memory = ptr;
    memcpy(&(mem->memory[mem->size]), contents, rs);
    mem->size += rs;
    mem->memory[mem->size] = 0;
    return rs;
}

static void rate_limit_wait(void)
{
    int fd = open(LLM_RATE_PATH, O_RDWR | O_CREAT, 0644);
    if (fd < 0) return;
    if (flock(fd, LOCK_EX) < 0) { close(fd); return; }

    char buf[64] = {0};
    lseek(fd, 0, SEEK_SET);
    read(fd, buf, sizeof(buf) - 1);
    double last = buf[0] ? atof(buf) : 0.0;

    const char *env = getenv("LLM_MIN_INTERVAL_SEC");
    int min_interval = env ? atoi(env) : LLM_MIN_INTERVAL_DEFAULT;
    double now = (double)time(NULL);
    double wait = last + min_interval - now;
    if (wait > 0) {
        log_msg("LLM rate limit: sleeping %.1fs", wait);
        sleep((unsigned int)wait + 1);
    }
    lseek(fd, 0, SEEK_SET);
    ftruncate(fd, 0);
    char ts[64];
    snprintf(ts, sizeof(ts), "%.0f\n", (double)time(NULL));
    write(fd, ts, strlen(ts));
    fsync(fd);
    flock(fd, LOCK_UN);
    close(fd);
}

static char *generate_single(const char *prompt, const char *url, const char *model)
{
    rate_limit_wait();
    cJSON *p = cJSON_CreateObject();
    cJSON_AddStringToObject(p, "model", model);
    cJSON_AddStringToObject(p, "prompt", prompt);
    cJSON_AddBoolToObject(p, "stream", 0);
    char *json_payload = cJSON_PrintUnformatted(p);
    cJSON_Delete(p);

    struct MemChunk chunk = { malloc(1), 0 };
    CURL *curl = curl_easy_init();
    curl_easy_setopt(curl, CURLOPT_URL, url);
    curl_easy_setopt(curl, CURLOPT_POSTFIELDS, json_payload);
    struct curl_slist *headers = NULL;
    headers = curl_slist_append(headers, "Content-Type: application/json");
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, headers);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, write_mem_cb);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, (void *)&chunk);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 360L);

    CURLcode res = curl_easy_perform(curl);
    curl_slist_free_all(headers);
    curl_easy_cleanup(curl);
    free(json_payload);

    if (res != CURLE_OK) {
        log_msg("LLM %s failed: %s", url, curl_easy_strerror(res));
        free(chunk.memory);
        return NULL;
    }
    cJSON *resp = cJSON_Parse(chunk.memory);
    free(chunk.memory);
    if (!resp) return NULL;
    cJSON *txt = cJSON_GetObjectItem(resp, "response");
    char *out = (txt && txt->valuestring) ? strdup(txt->valuestring) : NULL;
    cJSON_Delete(resp);
    return out;
}

static char *generate(const char *prompt, const char *model_override)
{
    const char *urls[3]   = { LLM_PRIMARY_URL, LLM_FALLBACK_URL, LLM_LOCAL_URL };
    const char *models[3] = { LLM_PRIMARY_MODEL, LLM_FALLBACK_MODEL, LLM_LOCAL_MODEL };

    if (model_override) {
        /* If a specific model is requested, try all endpoints with that model */
        for (int i = 0; i < 3; i++) {
            log_msg("Trying LLM endpoint %d (%s) with model %s", i+1, urls[i], model_override);
            char *r = generate_single(prompt, urls[i], model_override);
            if (r) return r;
        }
    } else {
        for (int i = 0; i < 3; i++) {
            log_msg("Trying LLM endpoint %d: %s (%s)", i+1, urls[i], models[i]);
            char *r = generate_single(prompt, urls[i], models[i]);
            if (r) return r;
        }
    }
    log_msg("All LLM endpoints failed");
    return strdup("");
}

/* ---------- Reply Options (loaded from JSON) ---------- */
static int load_reply_db(void)
{
    FILE *f = fopen(REPLY_JSON_PATH, "r");
    if (!f) { log_msg("Cannot open %s", REPLY_JSON_PATH); return -1; }
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *buf = malloc(sz + 1);
    fread(buf, 1, sz, f);
    buf[sz] = 0;
    fclose(f);
    reply_db = cJSON_Parse(buf);
    free(buf);
    return reply_db ? 0 : -1;
}

static char **get_reply_options(const char *intent, int count, int *out_count)
{
    cJSON *base = cJSON_GetObjectItem(reply_db, intent);
    if (!base) base = cJSON_GetObjectItem(reply_db, "default");
    int base_count = cJSON_GetArraySize(base);
    cJSON *defaults = cJSON_GetObjectItem(reply_db, "default");

    int need = count;
    if (need > base_count && defaults) {
        int extra = cJSON_GetArraySize(defaults);
        if (need > base_count + extra) need = base_count + extra;
    } else if (need > base_count) {
        need = base_count;
    }
    *out_count = need;

    char **result = malloc(sizeof(char*) * need);
    for (int i = 0; i < need; i++) {
        cJSON *item = (i < base_count) ? cJSON_GetArrayItem(base, i)
                                       : cJSON_GetArrayItem(defaults, i - base_count);
        result[i] = strdup((item && item->valuestring) ? item->valuestring : "...");
    }
    return result;
}

/* ---------- Watson ---------- */
static char *watson_select_reply(const char *user_text, const char *intent,
                                 const char *context, int *option_num)
{
    char *memories = load_memory();
    int opt_count = 0;
    char **options = get_reply_options(intent, 4, &opt_count);

    char options_block[2048] = {0};
    for (int i = 0; i < opt_count; i++) {
        char line[256];
        snprintf(line, sizeof(line), "%d. %s\n", i+1, options[i]);
        strncat(options_block, line, sizeof(options_block) - strlen(options_block) - 1);
    }

    char prompt[4096];
    const char *mem_block = (memories && memories[0]) ? memories : "(no previous context)";
    if (context && context[0]) {
        snprintf(prompt, sizeof(prompt),
            "%s\n\n%s\n\n%s\n\nUser says: \"%s\"\n\n"
            "Select the best reply (respond with only the number 1-%d):\n\n%s",
            SYSTEM_PROMPT, context, mem_block, user_text, opt_count, options_block);
    } else {
        snprintf(prompt, sizeof(prompt),
            "%s\n\n%s\n\nUser says: \"%s\"\n\n"
            "Select the best reply (respond with only the number 1-%d):\n\n%s",
            SYSTEM_PROMPT, mem_block, user_text, opt_count, options_block);
    }

    char *raw = generate(prompt, NULL);
    int selected = 1;
    for (char *p = raw; *p; p++) {
        if (*p >= '1' && *p <= '9') {
            int cand = *p - '0';
            if (*(p+1) == '0') cand = 10;
            if (cand <= opt_count) { selected = cand; break; }
        }
    }
    *option_num = selected;
    char *result = strdup(options[selected - 1]);

    for (int i = 0; i < opt_count; i++) free(options[i]);
    free(options);
    free(memories);
    free(raw);
    return result;
}

/* ---------- External Tool Runner ---------- */
static char *run_external(const char *cmd, char *const argv[],
                          const char *env_key, const char *env_val)
{
    int out_pipe[2];
    pipe(out_pipe);
    pid_t pid = fork();
    if (pid == 0) {
        close(out_pipe[0]);
        dup2(out_pipe[1], STDOUT_FILENO);
        close(out_pipe[1]);
        if (env_key) setenv(env_key, env_val, 1);
        execvp(cmd, argv);
        _exit(127);
    }
    close(out_pipe[1]);
    char buf[4096];
    ssize_t n = read(out_pipe[0], buf, sizeof(buf) - 1);
    close(out_pipe[0]);
    int status;
    waitpid(pid, &status, 0);
    if (n > 0) {
        buf[n] = 0;
        while (n > 0 && isspace((unsigned char)buf[n-1])) buf[--n] = 0;
        return strdup(buf);
    }
    return strdup("");
}

/* ---------- Function Detection & Execution ---------- */
typedef struct {
    const char *name;
    const char *keywords[10];
    int kw_count;
} FuncDef;

static FuncDef funcs[] = {
    {"save_note",    {"save","remember","note this","write down","record","don't forget","log this"}, 7},
    {"read_gmail",   {"gmail","email","inbox","check mail","messages","any new emails","check my mail"}, 7},
    {"send_picture", {"picture","image","photo","show me","send pic","what does it look like","screenshot"}, 7},
};

static char *detect_function(const char *text)
{
    if (!text) return NULL;
    char *t = strdup(text);
    for (char *p = t; *p; p++) *p = (char)tolower((unsigned char)*p);
    for (size_t i = 0; i < sizeof(funcs)/sizeof(funcs[0]); i++) {
        for (int k = 0; k < funcs[i].kw_count; k++) {
            if (strstr(t, funcs[i].keywords[k])) {
                free(t);
                return strdup(funcs[i].name);
            }
        }
    }
    free(t);
    return NULL;
}

static char *execute_function(const char *func_name, cJSON *context)
{
    cJSON *chat_json = cJSON_GetObjectItem(context, "chat_id");
    long chat_id = chat_json ? (long)chat_json->valuedouble : 0;
    cJSON *msgid_json = cJSON_GetObjectItem(context, "message_id");
    long message_id = msgid_json ? (long)msgid_json->valuedouble : 0;
    cJSON *user_json = cJSON_GetObjectItem(context, "username");
    const char *username = user_json && user_json->valuestring ? user_json->valuestring : "unknown";
    cJSON *txt_json = cJSON_GetObjectItem(context, "text");
    const char *user_text = txt_json && txt_json->valuestring ? txt_json->valuestring : "";

    if (strcmp(func_name, "save_note") == 0) {
        FILE *f = fopen(NOTES_PATH, "a");
        if (f) {
            time_t now = time(NULL);
            struct tm *tm = localtime(&now);
            char ts[32];
            strftime(ts, sizeof(ts), "%Y-%m-%d %H:%M", tm);
            fprintf(f, "[%s] %.500s\n", ts, user_text);
            fclose(f);
            return strdup("Information saved to notes.");
        }
        return strdup("Failed to save note.");
    }
    else if (strcmp(func_name, "read_gmail") == 0) {
        char cid[32];
        snprintf(cid, sizeof(cid), "%ld", chat_id);
        char *argv[] = {
            "python3",
            BASE_DIR "/gmail_bridge.py",
            NULL
        };
        /* gmail_bridge.py reads TELEGRAM_CHAT_ID from env */
        char *out = run_external("python3", argv, "TELEGRAM_CHAT_ID", cid);
        /* stdout contains something like "[gmail_bridge] queued 3 new email(s)" */
        return out;
    }
    else if (strcmp(func_name, "send_picture") == 0) {
        cJSON *pic = cJSON_CreateObject();
        cJSON_AddNumberToObject(pic, "chat_id", chat_id);
        cJSON_AddNumberToObject(pic, "reply_to", message_id);
        cJSON_AddStringToObject(pic, "text", "[IMAGE_REQUESTED]");
        cJSON *meta = cJSON_CreateObject();
        cJSON_AddStringToObject(meta, "type", "image_request");
        cJSON_AddStringToObject(meta, "requested_by", username);
        cJSON_AddItemToObject(pic, "meta", meta);
        append_jsonl(OUTBOX_PATH, pic);
        cJSON_Delete(pic);
        return strdup("Picture request queued.");
    }
    return strdup("Unknown action.");
}

/* ---------- Memory Store ---------- */
static char *shorten(const char *text, int max_chars)
{
    if (!text || !text[0]) return strdup("");
    char *buf = malloc(strlen(text) + 1);
    int j = 0, sp = 0;
    for (int i = 0; text[i]; i++) {
        if (isspace((unsigned char)text[i])) {
            if (!sp && j > 0) buf[j++] = ' ';
            sp = 1;
        } else {
            buf[j++] = text[i];
            sp = 0;
        }
    }
    if (j > 0 && buf[j-1] == ' ') j--;
    buf[j] = 0;
    if (j <= max_chars) return buf;
    int cut = max_chars - 1;
    if (cut <= 0) { free(buf); return strdup("…"); }
    buf[cut] = 0;
    while (cut > 0 && strchr(" ,.;:-", buf[cut-1])) cut--;
    buf[cut] = 0;
    char *r = malloc(cut + 4);
    strcpy(r, buf);
    strcat(r, "…");
    free(buf);
    return r;
}

static void append_debug(const char *user_text, const char *full_reply)
{
    ensure_parent(DEBUG_LOG_PATH);
    FILE *f = fopen(DEBUG_LOG_PATH, "a");
    if (!f) return;
    time_t now = time(NULL);
    struct tm *tm = localtime(&now);
    char ts[32];
    strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S", tm);
    fprintf(f, "\n[%s] USER: %s\n", ts, user_text);
    fprintf(f, "[%s] WATSON_FULL: %s\n", ts, full_reply);
    fclose(f);
}

static char *load_memory(void)
{
    FILE *f = fopen(MEMORY_PATH, "r");
    if (!f) return strdup("");
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *d = malloc(sz + 1);
    fread(d, 1, sz, f);
    d[sz] = 0;
    fclose(f);
    if (sz > MEMORY_MAX_CHARS) {
        char *t = strdup(d + sz - MEMORY_MAX_CHARS);
        free(d);
        return t;
    }
    return d;
}

static void update_memory(const char *user_text, const char *short_reply)
{
    ensure_parent(MEMORY_PATH);
    char *cur = load_memory();
    time_t now = time(NULL);
    struct tm *tm = localtime(&now);
    char ts[32];
    strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S", tm);
    char entry[1024];
    snprintf(entry, sizeof(entry), "\n[%s] U: %s\n[%s] W: %s\n", ts, user_text, ts, short_reply);
    size_t cl = strlen(cur) + strlen(entry) + 1;
    char *comb = malloc(cl);
    strcpy(comb, cur);
    strcat(comb, entry);
    if (strlen(comb) > MEMORY_MAX_CHARS) {
        char *t = strdup(comb + strlen(comb) - MEMORY_MAX_CHARS);
        free(comb);
        comb = t;
    }
    FILE *f = fopen(MEMORY_PATH, "w");
    if (f) { fputs(comb, f); fclose(f); }
    free(cur);
    free(comb);
}

/* ---------- JSONL / State ---------- */
static cJSON *read_jsonl(const char *path)
{
    cJSON *arr = cJSON_CreateArray();
    FILE *f = fopen(path, "r");
    if (!f) return arr;
    char line[4096];
    while (fgets(line, sizeof(line), f)) {
        size_t len = strlen(line);
        if (len > 0 && line[len-1] == '\n') line[--len] = 0;
        if (len > 0 && line[len-1] == '\r') line[--len] = 0;
        if (!line[0]) continue;
        cJSON *item = cJSON_Parse(line);
        if (item) cJSON_AddItemToArray(arr, item);
    }
    fclose(f);
    return arr;
}

static void append_jsonl(const char *path, cJSON *rec)
{
    ensure_parent(path);
    FILE *f = fopen(path, "a");
    if (!f) return;
    char *s = cJSON_PrintUnformatted(rec);
    fprintf(f, "%s\n", s);
    free(s);
    fclose(f);
}

static cJSON *load_state(void)
{
    FILE *f = fopen(STATE_PATH, "r");
    cJSON *st = NULL;
    if (f) {
        fseek(f, 0, SEEK_END);
        long sz = ftell(f);
        fseek(f, 0, SEEK_SET);
        char *buf = malloc(sz + 1);
        fread(buf, 1, sz, f);
        buf[sz] = 0;
        st = cJSON_Parse(buf);
        free(buf);
        fclose(f);
    }
    if (!st) {
        st = cJSON_CreateObject();
        cJSON_AddNumberToObject(st, "last_processed_update_id", 0);
    }
    return st;
}

static void save_state(cJSON *state)
{
    char *s = cJSON_Print(state);
    char tmp[512];
    snprintf(tmp, sizeof(tmp), "%s.tmp", STATE_PATH);
    FILE *f = fopen(tmp, "w");
    if (f) { fputs(s, f); fclose(f); rename(tmp, STATE_PATH); }
    free(s);
}

/* ---------- Message Processor ---------- */
static cJSON *process_message(cJSON *msg)
{
    long update_id  = (long)cJSON_GetObjectItem(msg, "update_id")->valuedouble;
    long chat_id    = (long)cJSON_GetObjectItem(msg, "chat_id")->valuedouble;
    long message_id = (long)cJSON_GetObjectItem(msg, "message_id")->valuedouble;
    const char *username = cJSON_GetObjectItem(msg, "username")->valuestring;
    const char *user_text = cJSON_GetObjectItem(msg, "text")->valuestring;
    if (!user_text || !user_text[0]) {
        log_msg("Empty message update_id=%ld, skipping", update_id);
        return NULL;
    }

    log_msg("Processing update_id=%ld from %s: %.60s...", update_id, username, user_text);

    char *func_name = detect_function(user_text);
    char *action_context = NULL;
    char *action_result = NULL;
    if (func_name) {
        log_msg("Function detected: %s", func_name);
        action_result = execute_function(func_name, msg);
        if (action_result) {
            size_t cl = strlen(action_result) + 64;
            action_context = malloc(cl);
            snprintf(action_context, cl, "[Action performed: %s. Result: %s]\n",
                     func_name, action_result);
        }
        log_msg("Action result: %s", action_result ? action_result : "");
    }

    int option_num = 0;
    const char *intent = func_name ? "watson_ack" : "default";
    char *reply = watson_select_reply(user_text, intent, action_context, &option_num);

    char *final_reply = reply;
    char *combined = NULL;
    if (func_name && strcmp(func_name, "read_gmail") == 0 && action_result) {
        size_t cl = strlen(reply) + strlen(action_result) + 4;
        combined = malloc(cl);
        snprintf(combined, cl, "%s %s", reply, action_result);
        final_reply = combined;
    } else if (func_name && strcmp(func_name, "save_note") == 0) {
        size_t cl = strlen(reply) + 32;
        combined = malloc(cl);
        snprintf(combined, cl, "%s I've noted that down.", reply);
        final_reply = combined;
    }

    char *short_input = shorten(user_text, 200);
    char *short_reply = shorten(final_reply, 200);
    char dbg[1024];
    snprintf(dbg, sizeof(dbg), "Selected option %d: %s (action: %s)",
             option_num, final_reply, func_name ? func_name : "none");
    append_debug(short_input, dbg);
    update_memory(short_input, short_reply);

    cJSON *out = cJSON_CreateObject();
    cJSON_AddNumberToObject(out, "chat_id", chat_id);
    cJSON_AddNumberToObject(out, "reply_to", message_id);
    cJSON_AddStringToObject(out, "text", final_reply);
    cJSON *meta = cJSON_CreateObject();
    cJSON_AddNumberToObject(meta, "option", option_num);
    cJSON_AddNumberToObject(meta, "update_id", update_id);
    cJSON_AddStringToObject(meta, "action", func_name ? func_name : "none");
    cJSON_AddStringToObject(meta, "username", username);
    cJSON_AddItemToObject(out, "meta", meta);

    log_msg("Processed update_id=%ld -> option %d, action=%s",
            update_id, option_num, func_name ? func_name : "none");

    free(func_name);
    free(action_result);
    free(action_context);
    free(reply);
    free(combined);
    free(short_input);
    free(short_reply);
    return out;
}

static int cmp_update_id(const void *a, const void *b)
{
    cJSON *ja = *(cJSON **)a;
    cJSON *jb = *(cJSON **)b;
    long ida = (long)cJSON_GetObjectItem(ja, "update_id")->valuedouble;
    long idb = (long)cJSON_GetObjectItem(jb, "update_id")->valuedouble;
    return (ida > idb) - (ida < idb);
}

static int process_inbox_to_outbox(int max_items)
{
    cJSON *state = load_state();
    long last_done = (long)cJSON_GetObjectItem(state, "last_processed_update_id")->valuedouble;
    cJSON *inbox = read_jsonl(INBOX_PATH);
    int inbox_len = cJSON_GetArraySize(inbox);

    cJSON **pending = NULL;
    int pending_count = 0;
    for (int i = 0; i < inbox_len; i++) {
        cJSON *m = cJSON_GetArrayItem(inbox, i);
        long id = (long)cJSON_GetObjectItem(m, "update_id")->valuedouble;
        if (id > last_done) {
            pending = realloc(pending, sizeof(cJSON*) * (pending_count + 1));
            pending[pending_count++] = m;
        }
    }
    if (pending_count == 0) {
        log_msg("No new messages to process");
        cJSON_Delete(state);
        cJSON_Delete(inbox);
        free(pending);
        return 0;
    }
    qsort(pending, pending_count, sizeof(cJSON*), cmp_update_id);

    int processed = 0;
    long max_id = last_done;
    for (int i = 0; i < pending_count && i < max_items; i++) {
        cJSON *msg = pending[i];
        long uid = (long)cJSON_GetObjectItem(msg, "update_id")->valuedouble;
        cJSON *out = process_message(msg);
        if (out) {
            append_jsonl(OUTBOX_PATH, out);
            cJSON_Delete(out);
            processed++;
        }
        if (uid > max_id) max_id = uid;
    }
    if (processed > 0) {
        cJSON_SetNumberValue(cJSON_GetObjectItem(state, "last_processed_update_id"), (double)max_id);
        save_state(state);
        log_msg("Checkpoint: last_processed_update_id=%ld, processed=%d", max_id, processed);
    }
    cJSON_Delete(state);
    cJSON_Delete(inbox);
    free(pending);
    return processed;
}

/* ---------- PID / Signal ---------- */
static void write_pid(void)
{
    FILE *f = fopen(PID_FILE, "w");
    if (f) { fprintf(f, "%d\n", getpid()); fclose(f); }
}

static void remove_pid(void)
{
    unlink(PID_FILE);
}

static void handle_sig(int sig)
{
    (void)sig;
    keep_running = 0;
}

/* ---------- Main ---------- */
int main(int argc, char **argv)
{
    int max_items = MAX_PER_RUN_DEFAULT;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--max") == 0 && i + 1 < argc) {
            max_items = atoi(argv[++i]);
        }
    }

    signal(SIGTERM, handle_sig);
    signal(SIGINT, handle_sig);
    write_pid();

    if (load_reply_db() < 0) {
        log_msg("Failed to load reply_options.json");
        remove_pid();
        return 1;
    }

    log_msg("Agent runner started (max_per_run=%d)", max_items);
    int processed = process_inbox_to_outbox(max_items);
    log_msg("Completed: processed=%d", processed);

    cJSON_Delete(reply_db);
    remove_pid();
    return 0;
}
