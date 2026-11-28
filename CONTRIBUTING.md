# Contributing

Use Python 3.10 or newer and install the project in a virtual environment.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

For bugs, share a minimal synthetic CSV and contract, the command you ran,
and the actual and expected output. Use fake headers and values in public
reports when those names or values come from private data.

For a change, open a focused pull request with one example of what improves
and the checks you ran. Keep the runtime free of external dependencies and
preserve the meanings of existing exit codes and JSON fields.
