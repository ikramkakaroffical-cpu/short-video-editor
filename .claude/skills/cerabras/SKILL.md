---
name: llm-call
description: Use this to write code to call an LLM using the Anthropic Python SDK with the claude-opus-5-5 model
---

# Calling an LLM via the Anthropic SDK

These instructions allow you to write code to call the Claude Opus 5.5 model.
This method uses the Anthropic Python SDK.

## Setup

The CLAUDE_API_KEY must be set in the .env file and loaded in as an environment variable.

The uv project must include anthropic, pydantic and python-dotenv.
`uv add anthropic pydantic python-dotenv`

## Code snippets

Use code like these examples in order to call Claude.

### Imports and constants

```python
import os
from anthropic import Anthropic
MODEL = "claude-opus-5-5"
client = Anthropic(api_key=os.environ["CLAUDE_API_KEY"])
```

### Code to call Claude for a text response

```python
response = client.messages.create(model=MODEL, max_tokens=1024, system=system_prompt, messages=messages)
result = next(block.text for block in response.content if block.type == "text")
```

### Code to call Claude for a Structured Outputs response

```python
response = client.messages.parse(model=MODEL, max_tokens=1024, system=system_prompt, messages=messages, output_format=MyBaseModelSubclass)
result_as_object = response.parsed_output
```

The system prompt goes in the `system` parameter, not in the messages list.