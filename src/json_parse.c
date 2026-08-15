#include "json_parse.h"
#include "debug_log.h"
#include "cJSON.h"
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

char *json_extract_generate_response(const char *json_text) {
    cJSON *root = cJSON_Parse(json_text);
    if (!root) {
        LOG_ERROR("json_parse", "Failed to parse JSON");
        return NULL;
    }
    cJSON *resp = cJSON_GetObjectItemCaseSensitive(root, "response");
    char *out = NULL;
    if (cJSON_IsString(resp) && resp->valuestring) {
        out = _strdup(resp->valuestring);
        LOG_DEBUG("json_parse", "Extracted generate response: %.80s...", out);
    } else {
        LOG_WARN("json_parse", "No 'response' field in JSON");
    }
    cJSON_Delete(root);
    return out;
}

char *json_extract_chat_content(const char *json_text) {
    cJSON *root = cJSON_Parse(json_text);
    if (!root) {
        LOG_ERROR("json_parse", "Failed to parse JSON");
        return NULL;
    }
    cJSON *msg = cJSON_GetObjectItemCaseSensitive(root, "message");
    char *out = NULL;
    if (msg) {
        cJSON *content = cJSON_GetObjectItemCaseSensitive(msg, "content");
        if (cJSON_IsString(content) && content->valuestring) {
            out = _strdup(content->valuestring);
            LOG_DEBUG("json_parse", "Extracted chat content: %.80s...", out);
        }
    }
    if (!out) {
        LOG_WARN("json_parse", "No 'message.content' field in JSON");
    }
    cJSON_Delete(root);
    return out;
}

int json_extract_first_int(const char *text) {
    if (!text) return 0;
    while (*text) {
        if (isdigit((unsigned char)*text)) {
            return atoi(text);
        }
        text++;
    }
    return 0;
}
