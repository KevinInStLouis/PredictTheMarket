/* llm_config.h
 * Pick your three LLM endpoints here.
 * The agent will try PRIMARY -> FALLBACK -> LOCAL.
 */
#ifndef LLM_CONFIG_H
#define LLM_CONFIG_H

/* 1. Primary smart LLM */
#define LLM_PRIMARY_URL   "http://192.168.1.100:11434/api/generate"
#define LLM_PRIMARY_MODEL "llama3:70b"

/* 2. Fallback smart LLM */
#define LLM_FALLBACK_URL   "http://192.168.1.101:11434/api/generate"
#define LLM_FALLBACK_MODEL "mixtral"

/* 3. Onboard Pi LLM (always available) */
#define LLM_LOCAL_URL   "http://127.0.0.1:11434/api/generate"
#define LLM_LOCAL_MODEL "smollm2:135m-instruct-Q4_K_S"

#endif
