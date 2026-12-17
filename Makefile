.DEFAULT_GOAL := all
include juce.mk

MPICXX ?= mpicxx
MPIEXEC ?= mpirun
MPI_FLAGS ?= $(shell if grep -qi microsoft /proc/sys/kernel/osrelease && $(MPIEXEC) --version 2>/dev/null | grep -q "Open MPI"; then echo "--use-hwthread-cpus --bind-to none"; fi)
BENCH_ARGS ?=
FLAGS := -std=c++17 -O3 -Wall -Wextra -Wpedantic -I. $(JUCE_FLAGS)
OMP := -fopenmp -DOMPI_SKIP_MPICXX -DMPICH_SKIP_MPICXX

.PHONY: all check demo bench clean
all: hertz starter

build/hertz.o: Render/hertz.cpp Render/Music.h Render/Options.h Source/SineVoice.h $(JUCE_READY) Makefile
	$(MPICXX) $(FLAGS) $(OMP) -c $< -o $@

build/starter.o: Render/starter.cpp Source/SineVoice.h $(JUCE_READY) Makefile
	$(CXX) $(FLAGS) -c $< -o $@

hertz: build/hertz.o $(JUCE_OBJECTS)
	$(MPICXX) $(OMP) $^ $(JUCE_LIBS) -o $@

starter: build/starter.o $(JUCE_OBJECTS)
	$(CXX) $^ $(JUCE_LIBS) -o $@

check: all
	./starter
	MPIEXEC="$(MPIEXEC)" MPI_FLAGS="$(MPI_FLAGS)" python3 check.py

demo: hertz
	./hertz serial --trials 3
	./hertz openmp --threads 4 --trials 3
	$(MPIEXEC) $(MPI_FLAGS) -n 4 ./hertz mpi --trials 3
	$(MPIEXEC) $(MPI_FLAGS) -n 2 ./hertz hybrid --threads 2 --score demo.score --wav demo.wav

bench: hertz
	OMP_PROC_BIND=false OMP_WAIT_POLICY=passive MPIEXEC="$(MPIEXEC)" MPI_FLAGS="$(MPI_FLAGS)" python3 bench.py $(BENCH_ARGS)

clean:
	$(RM) hertz starter build/hertz.o build/starter.o $(JUCE_OBJECTS) $(JUCE_READY)
