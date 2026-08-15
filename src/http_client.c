#include "http_client.h"
#include "debug_log.h"
#include <windows.h>
#include <winhttp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#pragma comment(lib, "winhttp.lib")

static WCHAR *to_wchar(const char *str) {
    int len = MultiByteToWideChar(CP_UTF8, 0, str, -1, NULL, 0);
    if (len <= 0) return NULL;
    WCHAR *wstr = (WCHAR *)malloc(len * sizeof(WCHAR));
    if (!wstr) return NULL;
    MultiByteToWideChar(CP_UTF8, 0, str, -1, wstr, len);
    return wstr;
}

static char *winhttp_post(const char *url_str, const char *json_payload) {
    WCHAR *wurl = to_wchar(url_str);
    if (!wurl) {
        LOG_ERROR("http_client", "to_wchar failed for URL");
        return NULL;
    }

    URL_COMPONENTS urlComp = {0};
    urlComp.dwStructSize = sizeof(urlComp);
    WCHAR host[256] = {0};
    WCHAR path[512] = {0};
    urlComp.lpszHostName = host;
    urlComp.dwHostNameLength = sizeof(host) / sizeof(WCHAR);
    urlComp.lpszUrlPath = path;
    urlComp.dwUrlPathLength = sizeof(path) / sizeof(WCHAR);

    if (!WinHttpCrackUrl(wurl, 0, 0, &urlComp)) {
        LOG_ERROR("http_client", "WinHttpCrackUrl failed, gle=%lu", GetLastError());
        free(wurl);
        return NULL;
    }
    free(wurl);

    HINTERNET hSession = WinHttpOpen(L"vision_navigator/1.0",
                                     WINHTTP_ACCESS_TYPE_DEFAULT_PROXY,
                                     WINHTTP_NO_PROXY_NAME,
                                     WINHTTP_NO_PROXY_BYPASS, 0);
    if (!hSession) {
        LOG_ERROR("http_client", "WinHttpOpen failed, gle=%lu", GetLastError());
        return NULL;
    }

    HINTERNET hConnect = WinHttpConnect(hSession, host, urlComp.nPort, 0);
    if (!hConnect) {
        LOG_ERROR("http_client", "WinHttpConnect failed, gle=%lu", GetLastError());
        WinHttpCloseHandle(hSession);
        return NULL;
    }

    DWORD flags = (urlComp.nScheme == INTERNET_SCHEME_HTTPS) ? WINHTTP_FLAG_SECURE : 0;
    HINTERNET hRequest = WinHttpOpenRequest(hConnect, L"POST", path,
                                            NULL, WINHTTP_NO_REFERER,
                                            WINHTTP_DEFAULT_ACCEPT_TYPES,
                                            flags);
    if (!hRequest) {
        LOG_ERROR("http_client", "WinHttpOpenRequest failed, gle=%lu", GetLastError());
        WinHttpCloseHandle(hConnect);
        WinHttpCloseHandle(hSession);
        return NULL;
    }

    WCHAR *wheaders = to_wchar("Content-Type: application/json\r\n");
    DWORD payload_len = (DWORD)strlen(json_payload);
    BOOL bResults = WinHttpSendRequest(hRequest,
                                       wheaders, (DWORD)-1,
                                       (LPVOID)json_payload, payload_len,
                                       payload_len, 0);
    free(wheaders);
    if (!bResults) {
        LOG_ERROR("http_client", "WinHttpSendRequest failed, gle=%lu", GetLastError());
        WinHttpCloseHandle(hRequest);
        WinHttpCloseHandle(hConnect);
        WinHttpCloseHandle(hSession);
        return NULL;
    }

    bResults = WinHttpReceiveResponse(hRequest, NULL);
    if (!bResults) {
        LOG_ERROR("http_client", "WinHttpReceiveResponse failed, gle=%lu", GetLastError());
        WinHttpCloseHandle(hRequest);
        WinHttpCloseHandle(hConnect);
        WinHttpCloseHandle(hSession);
        return NULL;
    }

    DWORD status = 0;
    DWORD statusSize = sizeof(status);
    WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                        WINHTTP_HEADER_NAME_BY_INDEX, &status, &statusSize,
                        WINHTTP_NO_HEADER_INDEX);
    LOG_DEBUG("http_client", "HTTP status: %lu", status);

    DWORD totalSize = 0;
    DWORD downloaded = 0;
    char *response = NULL;
    do {
        DWORD avail = 0;
        WinHttpQueryDataAvailable(hRequest, &avail);
        if (avail == 0) break;
        response = (char *)realloc(response, totalSize + avail + 1);
        if (!response) break;
        WinHttpReadData(hRequest, response + totalSize, avail, &downloaded);
        totalSize += downloaded;
        response[totalSize] = '\0';
    } while (downloaded > 0);

    WinHttpCloseHandle(hRequest);
    WinHttpCloseHandle(hConnect);
    WinHttpCloseHandle(hSession);

    if (!response) {
        LOG_ERROR("http_client", "No response body received");
        return NULL;
    }
    LOG_DEBUG("http_client", "Received %lu bytes", totalSize);
    return response;
}

static char *build_json_generate(const char *model, const char *prompt,
                                 const char *image_b64,
                                 int max_tokens, float temperature) {
    size_t extra = image_b64 ? strlen(image_b64) + 256 : 256;
    size_t len = strlen(model) + strlen(prompt) + extra + 512;
    char *json = (char *)malloc(len);
    if (!json) return NULL;

    if (image_b64) {
        snprintf(json, len,
            "{"
            "\"model\":\"%s\","
            "\"prompt\":\"%s\","
            "\"images\":[\"%s\"],"
            "\"stream\":false,"
            "\"options\":{\"num_predict\":%d,\"temperature\":%.2f}"
            "}",
            model, prompt, image_b64, max_tokens, temperature);
    } else {
        snprintf(json, len,
            "{"
            "\"model\":\"%s\","
            "\"prompt\":\"%s\","
            "\"stream\":false,"
            "\"options\":{\"num_predict\":%d,\"temperature\":%.2f}"
            "}",
            model, prompt, max_tokens, temperature);
    }
    return json;
}

static char *build_json_chat(const char *model, const char *prompt,
                             const char *image_b64,
                             int max_tokens, float temperature) {
    size_t extra = image_b64 ? strlen(image_b64) + 256 : 256;
    size_t len = strlen(model) + strlen(prompt) + extra + 512;
    char *json = (char *)malloc(len);
    if (!json) return NULL;

    if (image_b64) {
        snprintf(json, len,
            "{"
            "\"model\":\"%s\","
            "\"messages\":["
            "{\"role\":\"user\",\"content\":\"%s\",\"images\":[\"%s\"]}"
            "],"
            "\"stream\":false,"
            "\"options\":{\"num_predict\":%d,\"temperature\":%.2f}"
            "}",
            model, prompt, image_b64, max_tokens, temperature);
    } else {
        snprintf(json, len,
            "{"
            "\"model\":\"%s\","
            "\"messages\":["
            "{\"role\":\"user\",\"content\":\"%s\"}"
            "],"
            "\"stream\":false,"
            "\"options\":{\"num_predict\":%d,\"temperature\":%.2f}"
            "}",
            model, prompt, max_tokens, temperature);
    }
    return json;
}

char *http_generate(const char *url, const char *model,
                    const char *prompt, const char *image_b64,
                    int max_tokens, float temperature) {
    LOG_INFO("http_client", "POST generate to %s", url);
    char *json = build_json_generate(model, prompt, image_b64, max_tokens, temperature);
    if (!json) return NULL;
    char *resp = winhttp_post(url, json);
    free(json);
    return resp;
}

char *http_chat(const char *url, const char *model,
                const char *prompt, const char *image_b64,
                int max_tokens, float temperature) {
    LOG_INFO("http_client", "POST chat to %s", url);
    char *json = build_json_chat(model, prompt, image_b64, max_tokens, temperature);
    if (!json) return NULL;
    char *resp = winhttp_post(url, json);
    free(json);
    return resp;
}
