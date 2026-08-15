#ifndef JSON_PARSE_H
#define JSON_PARSE_H

/* Extract the "response" field from an Ollama /api/generate JSON response.
   Returns malloc'd string, or NULL on error. Caller must free(). */
char *json_extract_generate_response(const char *json_text);

/* Extract the assistant's "content" from an Ollama /api/chat JSON response.
   Returns malloc'd string, or NULL on error. Caller must free(). */
char *json_extract_chat_content(const char *json_text);

/* Extract first integer found in a string (ignores non-digits).
   Useful for parsing region numbers like "Region 5" or just "5".
   Returns 0 if no integer found (callers should validate). */
int json_extract_first_int(const char *text);

#endif /* JSON_PARSE_H */
