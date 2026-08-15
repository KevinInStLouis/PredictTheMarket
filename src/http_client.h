#ifndef HTTP_CLIENT_H
#define HTTP_CLIENT_H

/* Send a generate request to Ollama.
   'url' is full URL e.g. "http://192.168.1.210:11434/api/generate"
   'model' is e.g. "llava-phi3"
   'prompt' is the text prompt.
   'image_b64' is optional base64 PNG (can be NULL).
   'max_tokens' and 'temperature' control generation.
   Returns malloc'd response string, or NULL on error.
   Caller must free(). */
char *http_generate(const char *url, const char *model,
                    const char *prompt, const char *image_b64,
                    int max_tokens, float temperature);

/* Send a chat request to Ollama.
   'url', 'model' as above.
   'prompt' and 'image_b64' are the user's turn.
   Returns malloc'd assistant content, or NULL on error. */
char *http_chat(const char *url, const char *model,
                const char *prompt, const char *image_b64,
                int max_tokens, float temperature);

#endif /* HTTP_CLIENT_H */
