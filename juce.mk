JUCE_ARCHIVE := vendor/juce/juce-9.0.2.tar.gz
JUCE_READY := build/juce/.ready
JUCE_MODULES := build/juce/modules
JUCE_FLAGS := -isystem $(JUCE_MODULES) -DJUCE_GLOBAL_MODULE_SETTINGS_INCLUDED=1 -DJUCE_USE_CURL=0 -DNDEBUG -pthread
JUCE_LIBS := -pthread -lrt -ldl
JUCE_OBJECTS := build/juce_core.o build/juce_core_CompilationTime.o build/juce_core_zlib.o build/juce_audio_basics.o

$(JUCE_READY): $(JUCE_ARCHIVE) juce.mk
	mkdir -p build/juce
	tar -xzf $< --strip-components=1 -C build/juce
	touch $@

build/juce_core.o build/juce_core_CompilationTime.o: $(JUCE_READY)
	$(CXX) -std=c++17 -O3 $(JUCE_FLAGS) -c $(JUCE_MODULES)/juce_core/$(@F:.o=.cpp) -o $@

build/juce_core_zlib.o: $(JUCE_READY)
	$(CC) -O3 $(JUCE_FLAGS) -c $(JUCE_MODULES)/juce_core/juce_core_zlib.c -o $@

build/juce_audio_basics.o: $(JUCE_READY)
	$(CXX) -std=c++17 -O3 $(JUCE_FLAGS) -c $(JUCE_MODULES)/juce_audio_basics/juce_audio_basics.cpp -o $@
