# make            build, test, check the ROM, record everything
# make test       build and tests only: no ROM, no emulator
# make play       play the battle yourself in Mesen's window
# Options: ROM=path/to/smb1.nes  MESEN=path/to/Mesen
PYTHON ?= python3
ROMARG  = $(if $(ROM),--rom "$(ROM)")
EMUARG  = $(if $(MESEN),--mesen "$(MESEN)")

.PHONY: all build test verify capture play clean

all: capture

build:
	$(PYTHON) tools/asm6502.py
	$(PYTHON) tools/compile_streams.py
	$(PYTHON) tools/director.py
	$(PYTHON) tools/encode_ace_inputs.py

test: build
	$(PYTHON) tests/test_engine_6502.py
	$(PYTHON) tests/test_director_6502.py

verify: test
	$(PYTHON) tools/verify_chr_tiles.py $(ROMARG)
	$(PYTHON) tests/test_live_mesen.py $(ROMARG) $(EMUARG)

capture: verify
	$(PYTHON) tools/run_and_capture.py $(ROMARG) $(EMUARG)

play:
	$(PYTHON) tools/asm6502.py
	$(PYTHON) tools/compile_streams.py
	$(PYTHON) tools/director.py --live
	$(PYTHON) tools/run_and_capture.py --play $(ROMARG) $(EMUARG)

clean:
	rm -rf build
