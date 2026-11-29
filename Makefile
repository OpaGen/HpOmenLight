.PHONY: test test-gui driver preview
PYTHON ?= /usr/bin/python3

test:
	$(PYTHON) -m unittest discover -s tests -v
	$(CC) -std=c11 -Wall -Wextra -Werror tests/test_protocol.c -o /tmp/hpomenlight-protocol-test
	/tmp/hpomenlight-protocol-test

test-gui:
	$(PYTHON) -m unittest discover -s tests -p gui_smoke.py -v

driver:
	$(MAKE) -C driver

preview:
	./run.sh --demo
