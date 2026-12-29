# Using a local AI through Floci

Floci is a program that imitates AWS on your own computer. With a model in Ollama behind it,
Shelfwise can write its summaries without AWS and without cost.

1. Start Floci and Ollama, and set Floci up to pass Bedrock requests to an Ollama model such as
   `llama3.1:8b`.
2. In the Shelfwise folder: `pip install -e ".[aws]"`
3. Windows: `.\scripts\run_floci.ps1`. Elsewhere: copy `.env.floci.example` to `.env`, then
   `python scripts/check_floci.py` and `python app.py`.

The check runs one search in the sample shop and passes only if every text came from the local model.

In this mode Shelfwise uses dummy AWS keys and never contacts real AWS. The model name stays the
Claude one, because Floci maps it; the dollar amounts shown are what AWS would charge, not a real
cost. A failed local call is not repeated, since a slow model would only queue up more work.

**Tried:** the first version of Shelfwise ran this way in October 2026. The code has changed a lot
since and has not been run against Floci again.
