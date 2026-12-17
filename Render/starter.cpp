#include "Source/SineVoice.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace
{
constexpr int sampleRate = 48000;
constexpr int blockSize = 256;
constexpr int voiceSlots = 8;
constexpr int audioSeconds = 30;
constexpr float velocity = 0.11f;
const std::vector<int> chord{60, 62, 64, 65, 67, 69, 71, 72};

struct Render
{
    juce::AudioBuffer<float> audio;
    double milliseconds;
};

Render render(const std::vector<int>& notes, int frames)
{
    juce::Synthesiser synth;
    for (int voice = 0; voice < voiceSlots; ++voice)
        synth.addVoice(new SineVoice());
    synth.addSound(new SineSound());
    synth.setCurrentPlaybackSampleRate(sampleRate);

    juce::MidiBuffer noteOn;
    juce::MidiBuffer noEvents;
    for (const auto note : notes)
        noteOn.addEvent(juce::MidiMessage::noteOn(1, note, velocity), 0);

    juce::AudioBuffer<float> audio(2, frames);
    audio.clear();
    const auto start = std::chrono::steady_clock::now();
    for (int offset = 0; offset < frames; offset += blockSize)
    {
        const int count = std::min(blockSize, frames - offset);
        synth.renderNextBlock(audio, offset == 0 ? noteOn : noEvents, offset, count);
    }
    const auto stop = std::chrono::steady_clock::now();

    int activeVoices = 0;
    for (int voice = 0; voice < synth.getNumVoices(); ++voice)
        activeVoices += synth.getVoice(voice)->isVoiceActive();
    if (activeVoices != static_cast<int>(notes.size()))
        throw std::runtime_error("Unexpected number of active voices after render");

    return {std::move(audio), std::chrono::duration<double, std::milli>(stop - start).count()};
}

double estimatePitch(const juce::AudioBuffer<float>& audio)
{
    const auto* samples = audio.getReadPointer(0);
    double first = 0.0;
    double last = 0.0;
    int crossings = 0;
    for (int i = sampleRate / 4; i < audio.getNumSamples(); ++i)
    {
        if (samples[i - 1] <= 0.0f && samples[i] > 0.0f)
        {
            last = i - 1 - double(samples[i - 1]) / (samples[i] - samples[i - 1]);
            if (++crossings == 1)
                first = last;
        }
    }
    if (crossings < 2)
        throw std::runtime_error("Too few zero crossings");
    return (crossings - 1) * sampleRate / (last - first);
}

float verifyMix()
{
    constexpr int checkFrames = sampleRate;
    const auto mixed = render(chord, checkFrames);
    std::vector<float> reference(checkFrames, 0.0f);
    for (const auto note : chord)
    {
        const auto solo = render({note}, checkFrames);
        const auto* samples = solo.audio.getReadPointer(0);
        for (int frame = 0; frame < checkFrames; ++frame)
            reference[frame] += samples[frame];
    }

    float maximumError = 0.0f;
    for (int channel = 0; channel < 2; ++channel)
    {
        const auto* samples = mixed.audio.getReadPointer(channel);
        for (int frame = 0; frame < checkFrames; ++frame)
        {
            if (!std::isfinite(samples[frame]))
                throw std::runtime_error("Non-finite output sample");
            maximumError = std::max(maximumError, std::abs(samples[frame] - reference[frame]));
        }
    }
    if (maximumError > 1e-6f)
        throw std::runtime_error("Eight-voice mix did not match the summed solo voices");
    return maximumError;
}
}

int main()
try
{
    const auto a4 = render({69}, 2 * sampleRate);
    const double pitch = estimatePitch(a4.audio);
    if (std::abs(pitch - 440.0) > 0.5)
        throw std::runtime_error("A4 failed the 440 Hz check");

    std::cout << std::fixed << std::setprecision(6)
              << "A4 test: " << pitch << " Hz; expected 440 Hz +/- 0.5 Hz (PASS)\n"
              << "Eight-voice mix: maximum error " << verifyMix()
              << "; tolerance 0.000001 (PASS)\n";

    std::cout << "Workload: 8 held voices; 2 channels; 48000 Hz; 256-frame blocks; "
              << audioSeconds << " s; one render thread\n";
    render(chord, sampleRate * audioSeconds);
    std::array<double, 5> measurements{};
    for (std::size_t run = 0; run < measurements.size(); ++run)
    {
        const auto trial = render(chord, sampleRate * audioSeconds);
        measurements[run] = trial.milliseconds;
        std::cout << "Run " << run + 1 << ": " << trial.milliseconds << " ms\n";
    }
    std::sort(measurements.begin(), measurements.end());
    std::cout << "Median: " << measurements[measurements.size() / 2] << " ms\n";
}
catch (const std::exception& error)
{
    std::cerr << error.what() << '\n';
    return 1;
}
