"""The session that the reading page plays back.

tools/build.py really runs these commands and records what happens. `write` is
what the person does to their own files before typing the commands.
"""

STEPS = [
    {
        "title": "Start a repository",
        "commands": [["init"]],
        "text": [
            "A repository is a folder called .git. Everything keep knows is in there, as ordinary files.",
            "HEAD says you’re on a branch called main. There’s no file for main yet, because it has nothing to point to.",
        ],
    },
    {
        "title": "Add a file",
        "write": {"list.txt": "Buy milk\n"},
        "commands": [["add", "list.txt"]],
        "text": [
            "The content of list.txt becomes an object. Its name is the hash of what’s inside, so you’d get the same 40 characters on your own computer.",
            "The object doesn’t know it was called list.txt. That’s written in the index, the list of what goes into the next commit.",
        ],
    },
    {
        "title": "Commit it",
        "commands": [["commit", "-m", "Start a list"]],
        "text": [
            "This writes two more objects. A tree lists the names in your folder, and a commit points to the tree and says who, when and why.",
            "Then main gets its file. It holds the name of the commit and nothing else.",
        ],
    },
    {
        "title": "Change the file",
        "write": {"list.txt": "Buy milk\nBuy bread\n"},
        "commands": [["status"]],
        "text": [
            "Status hashes your files again and compares three lists: the last commit, the index, and what’s on disk.",
            "Look at the folder. Nothing in .git changed, because status only reads.",
        ],
    },
    {
        "title": "Add it again",
        "commands": [["add", "list.txt"]],
        "text": [
            "The new object holds the whole file, not the line you added. People often think Git stores differences. At this level, it stores complete copies.",
            "The old object stays where it was. That’s why you can go back.",
        ],
    },
    {
        "title": "Commit again",
        "commands": [["commit", "-m", "Add bread"]],
        "text": [
            "This commit has a parent line with the name of the first one. History is that chain, followed backwards.",
            "If anyone edits an old commit, its hash changes, and every commit after it stops matching.",
        ],
    },
    {
        "title": "Make a branch",
        "commands": [["branch", "dinner"]],
        "text": [
            "A branch is a file with one commit’s name in it: 40 characters and a line break. That’s why branches are instant, however big the project is.",
        ],
    },
    {
        "title": "Switch to it",
        "commands": [["switch", "dinner"]],
        "text": [
            "Both branches point to the same commit, so none of your files need to change. Only HEAD does.",
        ],
    },
    {
        "title": "Add a folder",
        "write": {"recipes/soup.txt": "Onions\nLentils\n"},
        "commands": [["add", "."], ["commit", "-m", "Plan dinner"]],
        "text": [
            "The recipes folder gets a tree of its own, and the main tree points to it.",
            "The dinner branch moves to the new commit. The main branch stays put.",
        ],
    },
    {
        "title": "Go back to main",
        "commands": [["switch", "main"]],
        "text": [
            "The recipes folder is gone from your files, and nothing is lost. Every object is still in .git, and the dinner branch still knows where to find them.",
        ],
    },
    {
        "title": "Open it in Git",
        "git": [["log", "--oneline", "--graph", "--all"], ["fsck", "--full"]],
        "text": [
            "Now the real Git reads the same folder. It finds both branches and all three commits.",
            "The second command checks every object. It prints nothing, because nothing is wrong.",
        ],
    },
]
