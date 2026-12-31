MJ ?= $(shell $(PY) -c "import mujoco,os;print(os.path.dirname(mujoco.__file__))")
PY ?= /home/user/venv/bin/python
CFLAGS = -O3 -march=native -ffast-math -fno-finite-math-only -fopenmp -Wall -std=gnu11 -mprefer-vector-width=512
hh: src/main.c src/level.c src/reflex.c src/body.c src/kitchen.c src/inject.c src/hh.h src/tour.h src/skills.h
	gcc $(CFLAGS) -I$(MJ)/include -o $@.tmp $(filter %.c,$^) $(wildcard $(MJ)/libmujoco.so*) -Wl,-rpath,$(MJ) -lm && mv $@.tmp $@
clean:
	rm -f hh
