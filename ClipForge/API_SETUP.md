# Optional integrations

**Quick Clip** ke liye YouTube Data API key ya AI subscription ki zarurat nahi hai. Online video ke liye internet aur retrieval aur editing ki permission chahiye. Local Whisper aur local scoring included hain.

## Discovery

1. Apne [Google Cloud console](https://console.cloud.google.com/) mein project chuno, YouTube Data API v3 enable karo aur API key banao. Key ko isi API tak restrict karo. Apna quota check karo.
2. Settings → Desktop & processing → Optional integrations & models mein key paste karo. Discovery tick karo. **Save desktop preferences** dabao.
3. Automatic Agent mein niche save karke Start agent dabao. [YouTube search](https://developers.google.com/youtube/data/reference/rest/v3/search/list) niche ka text Google ko bhejti hai. Minimum 30 minutes, default 180 minutes. Search now bhi quota use karta hai.
4. Queue mein sirf authorized videos approve karo. Approval har naye video ID ke liye chahiye. URL ka local matching ID ho toh source reuse hota hai. Unapproved results kabhi auto-render nahi hote. Pause ya Stop se scheduler control karo.

Discovery off karne se searches rukengi. Key revoke karne ke liye Google console use karo. Key chat, screenshot ya logs mein paste mat karo. Saved API keys Windows user protection se encrypted hain. Previous plain-text settings next save par migrate hoti hain.

## Local AI

Balanced + Auto local rules par bhi clips banata hai. Qwen 1.7B optional hai. Existing model ho toh use kar sakte ho. Naya model download karne ke liye pehle storage select aur save karo. Download / resume Qwen dabao. Pinned GGUF ka size 1,107,409,472 bytes hai. Temporary chunks ke liye bhi jagah rakho. SHA-256 mismatch par download accept nahi hota. Model folder change purani file move nahi karta. Ollama use karna ho toh locally running loopback server aur installed model select karo. Ollama alag optional installation hai.

## Cloud

OpenAI-compatible or Anthropic integrations existing editor mein optional hain. Provider ko off rakho agar transcript private rakhna hai. Quick Clip cloud review explicit selection par hi transcript text bhejta hai. Third-party API charges apply ho sakte hain. Koi auto-publishing integration configured nahi hai.
