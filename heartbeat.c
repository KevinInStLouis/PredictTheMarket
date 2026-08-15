/* heartbeat.c
 * Drop-in C replacement for heartbeat.py
 * Compile: gcc heartbeat.c -o heartbeat
 * Run:    ./heartbeat
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <time.h>
#include <unistd.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <dirent.h>
#include <errno.h>
#include <signal.h>
#include <sys/file.h>

#define BASE_DIR "/home/Standard/ollama_agent"
#define LOG_DIR  BASE_DIR "/logs"
#define PID_DIR  "/tmp/ollama_agent_pids"
#define PY       BASE_DIR "/venv/bin/python"

static FILE *log_fp = NULL;

static void log_msg(const char *level, const char *fmt, ...)
{
    char timebuf[32];
    char msgbuf[1024];
    time_t now = time(NULL);
    struct tm *tm_info = localtime(&now);

    strftime(timebuf, sizeof(timebuf), "%Y-%m-%d %H:%M:%S", tm_info);

    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msgbuf, sizeof(msgbuf), fmt, ap);
    va_end(ap);

    fprintf(stderr, "%s - heartbeat - %s - %s\n", timebuf, level, msgbuf);

    if (log_fp) {
        fprintf(log_fp, "%s - heartbeat - %s - %s\n", timebuf, level, msgbuf);
        fflush(log_fp);
    }
}

static void init_logging(void)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/heartbeat.log", LOG_DIR);
    log_fp = fopen(path, "a");
    if (!log_fp) {
        fprintf(stderr, "Failed to open log file %s: %s\n", path, strerror(errno));
        return;
    }
    /* Do not let child processes inherit the heartbeat log fd */
    int fd = fileno(log_fp);
    int flags = fcntl(fd, F_GETFD);
    if (flags >= 0) {
        fcntl(fd, F_SETFD, flags | FD_CLOEXEC);
    }
}

static void pid_path(const char *name, char *buf, size_t len)
{
    snprintf(buf, len, "%s/%s.pid", PID_DIR, name);
}

static int is_process_alive(const char *pid_file)
{
    char buf[64];
    int fd = open(pid_file, O_RDONLY);
    if (fd < 0) {
        return 0;
    }
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) {
        unlink(pid_file);
        return 0;
    }
    buf[n] = '\0';

    char *endptr;
    long pid = strtol(buf, &endptr, 10);
    if (endptr == buf || (*endptr != '\0' && *endptr != '\n' && *endptr != ' ')) {
        unlink(pid_file);
        return 0;
    }

    if (kill((pid_t)pid, 0) < 0) {
        unlink(pid_file);
        return 0;
    }
    return 1;
}

static pid_t start_daemon(const char *name, char *const args[])
{
    char pid_file[512];
    char log_file[512];
    pid_path(name, pid_file, sizeof(pid_file));

    time_t now = time(NULL);
    snprintf(log_file, sizeof(log_file), "%s/%s_%ld.log", LOG_DIR, name, (long)now);

    log_msg("INFO", "Starting daemon %s...", name);

    int fd = open(log_file, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd < 0) {
        log_msg("ERROR", "Failed to open log %s: %s", log_file, strerror(errno));
        return -1;
    }

    pid_t pid = fork();
    if (pid < 0) {
        close(fd);
        log_msg("ERROR", "Failed to fork for %s: %s", name, strerror(errno));
        return -1;
    }

    if (pid == 0) {
        if (setsid() < 0) {
            _exit(126);
        }
        if (dup2(fd, STDOUT_FILENO) < 0 || dup2(fd, STDERR_FILENO) < 0) {
            _exit(126);
        }
        close(fd);
        close(STDIN_FILENO);
        if (chdir(BASE_DIR) < 0) {
            _exit(126);
        }
        execvp(args[0], args);
        _exit(127);
    }

    close(fd);

    FILE *pf = fopen(pid_file, "w");
    if (pf) {
        fprintf(pf, "%d\n", (int)pid);
        fclose(pf);
    } else {
        log_msg("ERROR", "Failed to write PID file %s", pid_file);
    }

    log_msg("INFO", "Started %s (PID %d) -> %s", name, (int)pid, log_file);
    return pid;
}

static void ensure_daemon(const char *name, char *const args[])
{
    char pid_file[512];
    pid_path(name, pid_file, sizeof(pid_file));

    if (is_process_alive(pid_file)) {
        int fd = open(pid_file, O_RDONLY);
        if (fd >= 0) {
            char buf[64];
            ssize_t n = read(fd, buf, sizeof(buf) - 1);
            close(fd);
            if (n > 0) {
                buf[n] = '\0';
                log_msg("INFO", "%s already running (PID %s)", name, buf);
                return;
            }
        }
        log_msg("INFO", "%s already running", name);
        return;
    }

    log_msg("INFO", "%s not running, starting...", name);
    start_daemon(name, args);
}

static int run_sequential(const char *name, char *const args[], int timeout_sec)
{
    char log_file[512];
    time_t start = time(NULL);

    snprintf(log_file, sizeof(log_file), "%s/%s_%ld.log", LOG_DIR, name, (long)start);
    log_msg("INFO", "Running sequential step %s...", name);

    int fd = open(log_file, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd < 0) {
        log_msg("ERROR", "Failed to open log %s: %s", log_file, strerror(errno));
        return 125;
    }

    pid_t pid = fork();
    if (pid < 0) {
        close(fd);
        log_msg("ERROR", "Failed to fork for %s: %s", name, strerror(errno));
        return 125;
    }

    if (pid == 0) {
        if (dup2(fd, STDOUT_FILENO) < 0 || dup2(fd, STDERR_FILENO) < 0) {
            _exit(126);
        }
        close(fd);
        if (chdir(BASE_DIR) < 0) {
            _exit(126);
        }
        execvp(args[0], args);
        _exit(127);
    }

    close(fd);

    int status;
    while (1) {
        pid_t w = waitpid(pid, &status, WNOHANG);
        if (w == pid) {
            if (WIFEXITED(status)) {
                int code = WEXITSTATUS(status);
                log_msg("INFO", "%s completed with code %d", name, code);
                return code;
            } else {
                log_msg("ERROR", "%s terminated abnormally", name);
                return 125;
            }
        }
        if (w < 0) {
            log_msg("ERROR", "%s waitpid failed: %s", name, strerror(errno));
            return 125;
        }
        if (time(NULL) - start >= timeout_sec) {
            kill(pid, SIGKILL);
            waitpid(pid, &status, 0);
            log_msg("ERROR", "%s timed out after %ds", name, timeout_sec);
            return 124;
        }
        sleep(1);
    }
}

static void cleanup_stale_pids(void)
{
    DIR *d = opendir(PID_DIR);
    if (!d) {
        return;
    }

    struct dirent *ent;
    char path[512];
    char name[256];

    while ((ent = readdir(d)) != NULL) {
        size_t len = strlen(ent->d_name);
        if (len < 5 || strcmp(ent->d_name + len - 4, ".pid") != 0) {
            continue;
        }
        if (len - 4 >= sizeof(name)) {
            continue;
        }
        memcpy(name, ent->d_name, len - 4);
        name[len - 4] = '\0';

        snprintf(path, sizeof(path), "%s/%s", PID_DIR, ent->d_name);
        if (!is_process_alive(path)) {
            log_msg("DEBUG", "Cleaned up stale PID file for %s", name);
        }
    }
    closedir(d);
}

static int check_memory(void)
{
    FILE *f = fopen("/proc/meminfo", "r");
    if (!f) {
        return 1; /* fail open */
    }
    char line[256];
    long mem_available = 0;
    while (fgets(line, sizeof(line), f)) {
        if (strncmp(line, "MemAvailable:", 13) == 0) {
            mem_available = strtol(line + 13, NULL, 10);
            break;
        }
    }
    fclose(f);

    if (mem_available < 50000) {
        log_msg("WARNING", "Low memory: %ldKB available, skipping new workers", mem_available);
        return 0;
    }
    return 1;
}

static void ensure_dirs(void)
{
    struct stat st;
    if (stat(LOG_DIR, &st) < 0) {
        if (mkdir(LOG_DIR, 0755) < 0 && errno != EEXIST) {
            fprintf(stderr, "Failed to create %s: %s\n", LOG_DIR, strerror(errno));
        }
    }
    if (stat(PID_DIR, &st) < 0) {
        if (mkdir(PID_DIR, 0755) < 0 && errno != EEXIST) {
            fprintf(stderr, "Failed to create %s: %s\n", PID_DIR, strerror(errno));
        }
    }
}

int main(int argc, char **argv)
{
    (void)argc;
    (void)argv;

    ensure_dirs();
    init_logging();

    int lockfd = -1;
    {
        char lockfile[512];
        snprintf(lockfile, sizeof(lockfile), "%s/heartbeat.lock", PID_DIR);
        lockfd = open(lockfile, O_RDWR | O_CREAT, 0644);
        if (lockfd < 0) {
            log_msg("ERROR", "Cannot open lockfile %s: %s", lockfile, strerror(errno));
            return 1;
        }
        int flags = fcntl(lockfd, F_GETFD);
        if (flags >= 0) {
            fcntl(lockfd, F_SETFD, flags | FD_CLOEXEC);
        }
        if (flock(lockfd, LOCK_EX | LOCK_NB) < 0) {
            if (errno == EWOULDBLOCK || errno == EAGAIN) {
                log_msg("WARNING", "Another heartbeat is already running. Exiting.");
                close(lockfd);
                return 0;
            }
            log_msg("ERROR", "Cannot acquire lock: %s", strerror(errno));
            close(lockfd);
            return 1;
        }
    }

    time_t session = time(NULL);
    log_msg("INFO", "=== Heartbeat #%ld ===", (long)session);

    cleanup_stale_pids();

    if (!check_memory()) {
        log_msg("INFO", "=== Heartbeat #%ld complete (memory low) ===", (long)session);
        return 0;
    }

    /* --- SEQUENTIAL STEP: Telegram I/O --- */
    char *telegram_args[] = {PY, "telegram_bot.py", "--mode", "channel", NULL};
    int telegram_result = run_sequential("telegram_io", telegram_args, 60);
    if (telegram_result != 0) {
        log_msg("WARNING", "Telegram step failed with code %d", telegram_result);
    }

    /* --- DAEMON WORKERS --- */
    char *agent_args[] = {PY, "agent_runner.py", NULL};
    ensure_daemon("agent_runner", agent_args);

    char *reviewer_args[] = {PY, "command_reviewer.py", NULL};
    ensure_daemon("command_reviewer", reviewer_args);

    log_msg("INFO", "=== Heartbeat #%ld complete (took %.1fs) ===",
            (long)session, (double)(time(NULL) - session));

    if (log_fp) {
        fclose(log_fp);
    }
    if (lockfd >= 0) {
        close(lockfd);
    }
    return 0;
}
