# Research: Access for the local assistant

Measured on the owner's PC on 2026-11-29 (Ollama 0.40.19, `gemma4:12b-it-qat`, RTX 5070 12 GB).

## Can the model call tools?

**Decision**: use Ollama's native tool calling on `/api/chat`.

**Evidence**: `/api/show` lists `tools` among the model's capabilities. A request with three tool
definitions returned `message.tool_calls[0].function = {name: "read_file", arguments: {path: ...}}` with
`arguments` already an object; after a `{"role": "tool", "tool_name": ..., "content": ...}` message the
model answered from the result. With `stream: true` the tool call arrives in one chunk before the `done`
chunk. A question that needs no tool got a plain answer.

**Alternative rejected**: a hand-written JSON protocol in the prompt. Not needed.

## Context size

**Decision**: send `options.num_ctx = 16384` on every request from the app.

**Evidence**: 4,096 (Ollama default) is too small for tool definitions plus a document. At 8,192 and at
16,384 the model stayed fully on the GPU (`size_vram == size`, 7.4 GiB) at 75.8 tokens/s, the same speed as
before; GPU memory in use was 11.1 of 12.2 GB with the owner's other programs running. Using one fixed
value avoids reloading the model between requests.

## Web search without an account

**Decision**: Firecrawl's hosted search (`https://mcp.firecrawl.dev/v2/mcp`, tool `firecrawl_search`, no
account, free allowance of about 1,000 credits a month shared with the owner's other use of it), with
DuckDuckGo's HTML page as the second try. Pages are opened by the app itself, straight from their sites.

**Evidence**: scraping search pages from this PC is not dependable. DuckDuckGo answered the first requests,
then returned `202` challenge pages; Bing returned results that had nothing to do with the query; Brave,
Qwant and Wikipedia's API answered 429 or 403; Yahoo 500. The Firecrawl endpoint answered a single
JSON-RPC `tools/call` (no session needed) with relevant results every time. Ollama's own web search needs
an account key, which only the owner could create; it stays a possible later switch.

**Cost of the choice**: search words go to Firecrawl. The Access panel says so.

## Reading documents with the standard library

**Decision**: `.docx`, `.xlsx`, `.pptx` are zip files of XML: read with `zipfile` + `xml.etree`. HTML with
`html.parser`. Plain text with UTF-8, UTF-16 (by BOM) and Windows-1256 / 1252 fallbacks.

**PDF**: no PDF library is installed and the standard library has none. `pypdf` (pure Python, about 0.3 MB)
would be placed in `vendor/` and is installed only if the owner agrees. Without it a PDF returns a clear
"cannot be read yet" message.

## Folder picking

**Decision**: a short helper process (`tkinter.filedialog.askdirectory`) started by the server. `tkinter` is
present in this Python. The browser cannot give real folder paths, and paths typed into the page would let
a page bug add any folder.

## Blocking local addresses for page reading

**Decision**: resolve the host, refuse unless every address is public, then connect to the checked address
(keeping the host name for TLS). Redirects are followed by hand, each hop checked the same way. This also
closes the gap where a name resolves differently between the check and the connection.
