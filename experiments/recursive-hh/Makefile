MJ ?= $(shell $(PY) -c "import mujoco,os;print(os.path.dirname(mujoco.__file__))")
PY ?= /home/user/venv/bin/python
CFLAGS = -O3 -march=native -ffast-math -fno-finite-math-only -fopenmp -Wall -std=gnu11 -mprefer-vector-width=512
all: hh cell
hh: src/main.c src/level.c src/reflex.c src/body.c src/kitchen.c src/inject.c src/incell.c src/cell.h src/hh.h src/tour.h src/skills.h src/live.h src/self.h
	gcc $(CFLAGS) -DMJDIR='"$(MJ)"' -I$(MJ)/include -o $@.tmp $(filter %.c,$^) $(wildcard $(MJ)/libmujoco.so*) -Wl,-rpath,$(MJ) -lm && mv $@.tmp $@
cell: src/cell.c src/cell.h src/me.h
	gcc -O2 -Wall -std=gnu11 -rdynamic -I$(MJ)/include -o $@ src/cell.c $(wildcard $(MJ)/libmujoco.so*) -Wl,-rpath,$(MJ) -ldl -lm
clean:
	rm -f hh cell
