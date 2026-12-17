# HertZ

## What is it?

Hertz is an open-source synth plugin for Ableton, FL studio, and works standalone.
Currently it contains a single oscillator, Built in MIDI input, volume, Sample rate, and...

## Parallel offline rendering

The Linux renderer uses the plug-in's `Source/SineVoice.h`. It runs in serial, OpenMP, MPI and hybrid modes. The live audio path stays unchanged.

On Ubuntu or WSL, install `build-essential`, `openmpi-bin`, `libopenmpi-dev` and `python3`. The pinned [JUCE 9.0.2](vendor/juce/juce-9.0.2.tar.gz) core and audio basics sources are included for offline builds. See [JUCE licensing](JUCE-LICENSE.md).

```sh
make -j4
make check
make demo
```

`make demo` renders `demo.wav`. On Windows, `Demo.cmd` runs the build and demo in WSL.

```sh
./hertz serial --trials 10
./hertz openmp --threads 4 --trials 10
mpirun -n 4 ./hertz mpi --trials 10
mpirun --bind-to none -n 2 ./hertz hybrid --threads 2 --trials 10
```

Run `make bench BENCH_ARGS="--workers 4"` for a fresh sweep. To explore the [sample results](results/summary.csv) from a single six-core, twelve-thread i5-11400F, run `python3 plot.py --html-only` and open `charts/HertZ.html`.

## How to use it

1. Cmake configure preset
2. Cmake configure
3. Cmake build

## How to build it

### Making

After running cmake build, cmake will automatically try to download the pinned JUCE version into your dependencies folder. This means cmake and or Apple command line tools
are required to run.

### PROBLEMS with your JUCE library

Please make sure to go into `CmakeUserPresets.json` and add your JUCE directory into the `"JUCE_SOURCE_DIR/JUCE": (your directory here)`
This enables the make file to grab all the necessary libraries before compilation. Common errors could be if this is pointing to the wrong file path. 

### Configuring Intellisense

Intellisense should work after one successful make and Reload Window (If in VSCODE), If juce:: does not auto populate with attributes then please check the `CmakeLists.txt` file and find

```makefile
target_link_libraries(HertZ
    PRIVATE juce::juce_audio_utils
    PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_warning_flags)
```

Configure this to make sure it is using your appropriate libraries. 

### If all else fails

Run the build-mac.command and the run-mac.command if all else fails and for some reason you cannot get anything to work these are just bash scripts that will do all the work automatically for you.

### QNA

soon
