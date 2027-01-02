Note: Per-model generation-harness configuration. The repeated-run design is the same for every model. So is the prompt text on 23 of the 26 quantities; the three sign-clarified quantities use two clarifier wordings, one for seven April models and one for the other 24. The structured-output mechanism, completion budget, sampling regime, and reasoning configuration follow each provider's API surface and are therefore confounded with model identity. Completion budgets are truncation guards: reasoning tokens count against them on models that reason, so budgets were raised where required to avoid truncation. Anthropic keeps each Claude identifier listed here on one fixed snapshot; providers may update the models behind the identifiers marked alias. The output schema is a request to the model, not a guarantee: the parser requires an estimate and usable quantiles, not every schema field.

| Model | Provider path | Output mechanism | Completion budget | Sampling | Reasoning config | API identifier | Identifier type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GPT-5.5 | OpenAI Chat Completions | strict JSON schema | 1200 (8000 for the 40 re-elicited runs) | temperature 1.0, 5 answers per request (1 for the 40 re-elicited runs) | provider default effort | gpt-5.5 | alias |
| GPT-5.6 Sol | OpenAI Chat Completions | strict JSON schema | 8000 | temperature 1.0, 5 answers per request | provider default effort | gpt-5.6-sol | alias |
| GPT-5.6 Luna | OpenAI Chat Completions | strict JSON schema | 8000 | temperature 1.0, 5 answers per request | provider default effort | gpt-5.6-luna | alias |
| GPT-5.6 Terra | OpenAI Chat Completions | strict JSON schema | 8000 | temperature 1.0, 5 answers per request | provider default effort | gpt-5.6-terra | alias |
| GPT-5.4 | OpenAI Chat Completions | strict JSON schema | 1200 | temperature 1.0, 5 answers per request | provider default effort | gpt-5.4 | alias |
| GPT-5.4 mini | OpenAI Chat Completions | strict JSON schema | 1200 | temperature 1.0, 5 answers per request | provider default effort | gpt-5.4-mini | alias |
| GPT-5.4 nano | OpenAI Chat Completions | strict JSON schema | 1200 | temperature 1.0, 5 answers per request | provider default effort | gpt-5.4-nano | alias |
| Claude Fable 5 | native Anthropic API | strict JSON schema | 32000 | not set (provider default) | always-on reasoning | claude-fable-5 | pinned (dateless) |
| Claude Opus 4.8 | native Anthropic API | strict JSON schema | 32000 | not set (provider default) | off (provider default) | claude-opus-4-8 | pinned (dateless) |
| Claude Sonnet 5 | native Anthropic API | strict JSON schema | 32000 | not set (provider default) | adaptive (provider default) | claude-sonnet-5 | pinned (dateless) |
| Claude Opus 5 | native Anthropic API | strict JSON schema | 32000 | not set (provider default) | adaptive, on by default (provider default) | claude-opus-5 | pinned (dateless) |
| Claude Opus 4.7 | LiteLLM | forced function call | 1200 | temperature 1.0 | off (provider default) | claude-opus-4-7 | pinned (dateless) |
| Claude Sonnet 4.6 | LiteLLM | forced function call | 1200 | temperature 1.0 | off (provider default) | claude-sonnet-4-6 | pinned (dateless) |
| Claude Haiku 4.5 | LiteLLM | forced function call | 1200 | temperature 1.0 | off (provider default) | claude-haiku-4-5-20251001 | dated snapshot |
| Gemini 3.1 Pro | LiteLLM | forced JSON object | 1200 | temperature 1.0 | provider default thinking | gemini-3.1-pro-preview | preview alias |
| Gemini 3.5 Flash | LiteLLM | forced JSON object | 4000 | temperature 1.0 | provider default thinking | gemini-3.5-flash | alias |
| Gemini 3.6 Flash | LiteLLM | forced JSON object | 8000 | temperature 1.0 | provider default thinking | gemini-3.6-flash | alias |
| Gemini 3 Flash | LiteLLM | forced JSON object | 1200 | temperature 1.0 | provider default thinking | gemini-3-flash-preview | preview alias |
| Gemini 3.1 Flash-Lite | LiteLLM | forced JSON object | 1200 | temperature 1.0 | provider default thinking | gemini-3.1-flash-lite-preview | preview alias |
| Grok 4.20 | LiteLLM | forced function call | 1200 | temperature 1.0 | reasoning variant | xai/grok-4.20-reasoning | alias |
| Grok 4.3 | LiteLLM | forced function call | 4000 | temperature 1.0 | provider default | xai/grok-4.3 | alias |
| Grok 4.5 | LiteLLM | forced function call | 8000 | temperature 1.0 | provider default | xai/grok-4.5 | alias |
| DeepSeek V4 Pro | LiteLLM via OpenRouter | forced JSON object | 8000 | temperature 1.0 | provider default | openrouter/deepseek/deepseek-v4-pro | alias |
| Qwen 3.7 Max | LiteLLM via OpenRouter | forced JSON object | 8000 | temperature 1.0 | provider default | openrouter/qwen/qwen3.7-max | alias |
| Kimi K2.6 | LiteLLM via OpenRouter | forced JSON object | 8000 | temperature 1.0 | provider default | openrouter/moonshotai/kimi-k2.6 | alias |
| Kimi K3 | LiteLLM via OpenRouter | forced JSON object | 8000 | temperature 1.0 | provider default | openrouter/moonshotai/kimi-k3 | alias |
| GLM-5.2 | LiteLLM via OpenRouter | forced JSON object | 16000 | temperature 1.0 | provider default | openrouter/z-ai/glm-5.2 | alias |
| MiniMax M3 | LiteLLM via OpenRouter | forced JSON object | 8000 | temperature 1.0 | provider default | openrouter/minimax/minimax-m3 | alias |
| Grok 4.1 Fast | LiteLLM | forced function call | 1200 | temperature 1.0 | non-reasoning variant | xai/grok-4-1-fast-non-reasoning | alias |
| Qwen 3.8 Max | LiteLLM via OpenRouter | forced JSON object | 32000 | temperature 1.0 | provider default | openrouter/qwen/qwen3.8-max | alias |
| Inkling | LiteLLM via OpenRouter | forced JSON object | 24000 | temperature 1.0 | provider default | openrouter/thinkingmachines/inkling | alias |
