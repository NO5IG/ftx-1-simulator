# Build the RX CPU core (MAIN) in the tree.
# Run inside the flake's dev shell:  nix develop -c make
all:
	$(MAKE) -C main/rx
clean:
	$(MAKE) -C main/rx clean
.PHONY: all clean

# Every test script, one after another (about twenty-five minutes; the MAIN update takes ten).
test:
	python3 main/t_board.py
	python3 sim/t_panel.py
	python3 system/t_units.py
	python3 system/t_scope.py
	python3 system/t_fwupdate.py
	python3 system/t_sdcard.py
	python3 system/t_storage.py
	python3 system/t_memory.py
	python3 system/t_extbus.py
	python3 system/t_snapshot.py
	python3 system/t_audio.py
	python3 system/t_fwupdate_main.py
.PHONY: test
