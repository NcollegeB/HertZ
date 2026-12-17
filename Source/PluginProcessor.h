#pragma once

#include <juce_audio_processors/juce_audio_processors.h>
#include "SineVoice.h"
#include <array>

class HertzAudioProcessor final : public juce::AudioProcessor
{
public:
    HertzAudioProcessor();

    void prepareToPlay(double sampleRate, int maximumBlockSize) override;
    void releaseResources() override { reset(); }
    void reset() override;
    void processBlock(juce::AudioBuffer<float>&, juce::MidiBuffer&) override;
    using AudioProcessor::processBlock;
    bool isBusesLayoutSupported(const BusesLayout&) const override;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }
    const juce::String getName() const override { return "HertZ"; }
    bool acceptsMidi() const override { return true; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.05; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram(int) override {}
    const juce::String getProgramName(int) override { return {}; }
    void changeProgramName(int, const juce::String&) override {}
    void getStateInformation(juce::MemoryBlock&) override;
    void setStateInformation(const void*, int) override;


    // midi kb on screen 
    juce::MidiKeyboardState& getKeyboardState()
    {
        return keyboardState;
    }

    // vol slide
    juce::AudioProcessorValueTreeState& getParameterState()
    {
        return parameters;
    }

private:

    struct LiveSynth final : juce::Synthesiser
    {
        void resetPitchWheels() noexcept
        {
            for (auto& value : lastPitchWheelValues)
                value = 8192;
        }

        void handleController(int channel, int number, int value) override
        {
            if (number == 121 && channel >= 1 && channel <= 16)
            {
                lastPitchWheelValues[channel - 1] = 8192;
                handlePitchWheel(channel, 8192);
            }
            juce::Synthesiser::handleController(channel, number, value);
        }
    };

    LiveSynth synth;
    juce::AudioProcessorValueTreeState parameters;
    std::atomic<float>* volumeDb = nullptr;
    std::atomic<float>* tempoBpm = nullptr;
    std::atomic<float>* timingChoice = nullptr;
    std::atomic<float>* chordChoice = nullptr;
    std::atomic<float>* playbackChoice = nullptr;
    juce::SmoothedValue<float> gain;




    juce::MidiKeyboardState keyboardState;


    // arpeggiator
    juce::MidiBuffer arpBuffer;

    // held key
    int arpRoot = -1;

    std::array<int, 4> activeNotes {};
    int activeNoteCount = 0;
    int lastTiming = -1, lastChord = -1, lastPlayback = -1;
    int arpChannel = 1;
    int arpStep = 0;  

    float arpVelocity = 0.7f;

    double samplesPerStep = 1.0; 
    double samplesUntilStep = 0.0;



    void createArp(const juce::MidiBuffer& input, int numSamples, int playback);



    // boiler
    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(HertzAudioProcessor)
};
