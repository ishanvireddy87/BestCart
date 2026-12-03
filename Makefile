[System.IO.File]::WriteAllText("$PWD\Makefile", @"
.PHONY: lint fmt test check

lint:
`truff check .
`truff format --check .

fmt:
`truff check --fix .
`truff format .

test:
`tpytest --cov

check: lint test
"@)
