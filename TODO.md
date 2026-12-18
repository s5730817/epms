[+] - Check if extracted data already exists, if yes - update with new info
[+] - Need to change route namings to more conventional (get, set, update, delete, etc etc...)
[+] - Print json data in a table 
    [] - Need to look into nested data
[+] - Add part documentation link update
[+] - Refactor Jinja template for part
[+] - Make a "Keep file?" flag (keep/remove after parsing)
    [+] - Make sure documentation is removed/kept after parsing
[+] - Get rid of duplicate functionality between datasheet upload and update routes...
[+] - Move uploads folder
[+] - Work on frontend
    [+] - Change part interface
    [+] - Change menu interface
    [+] - Change login interface
[+] - Part quick search
[+] - Disable upload/update button while on-load
[+] - Move LLM to a separate server
[+] - Minor design changes to part display page

[] - Add option to deploy with local or cloud llm for data parsing
    [] - Call cloud inference? (Huggingface needs subscription for inference)
[] - Check/validate frontend field inputs
[] - Pop ups in case of an error
[] - Should I keep all the files? Only the latest one?
[] - Action logging?
[] - Add google and microsoft authentication
[] - Make sense of project structure
[] - Add tests

[?] - Fetch documentation from link provided
[?] - Think about how to minimise part duplicates, e.g. use names and documentation links to find existing part?
    [?] - Make a autocomplete/typeahead pattern
    [Thought] - Probably a bad idea for the scale of the app, considering I'll need to keep separate part description for each user
                E.g. if one user changes document for a part, it'll change for everyone
                Which would mean keeping user_id in mongo with each record
    [Thought] - Actually, a part from one manufacturer is going to have one datasheet anyway, and manufacturer name can be noted in the name, so, part can be searched up and already have documentation provided without an option to change it.

[x] - Check if someone can change part documentation even if part doesn't belong to them
    [Thought] - Falls under security testing, will cover in tests


[Note] - How to run llama-cpp-python[server]
python3 -m llama_cpp.server --model epms/modules/weights/Qwen2.5-7B-Instruct-Q3_K_M.gguf --chat_format chatml --n_gpu_layers -1 --port 8080   