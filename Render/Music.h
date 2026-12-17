#pragma once

#include "Source/SineVoice.h"
#include <algorithm>
#include <array>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <vector>

constexpr int rate = 48000;
constexpr int block = 256;
constexpr int limit = 32;
constexpr int maxMs = 120000;

struct Chord
{
    int frames;
    std::vector<int> notes;
};

struct Music
{
    std::vector<Chord> chords;
    int frames = 0;
    int voices = 0;
    bool release = false;

    static Music held(int voices, int ms)
    {
        const std::array<int, 8> keys{60, 62, 64, 65, 67, 69, 71, 72};
        Chord chord{ms * (rate / 1000), {}};
        for (int i = 0; i < voices; ++i)
            chord.notes.push_back(voices == 1 ? 69 : (i < 8 ? keys[i] : 28 + i));
        return {{chord}, chord.frames, voices, false};
    }

    static Music read(const std::string& text)
    {
        Music song;
        song.release = true;
        std::istringstream lines(text);
        std::string line;
        while (std::getline(lines, line))
        {
            if (line.find_first_not_of(" \t\r") == std::string::npos)
                continue;
            std::istringstream row(line);
            int ms;
            if (!(row >> ms) || ms < 100 || ms > maxMs - song.frames / (rate / 1000))
                throw std::runtime_error("Use 100 ms or longer per chord and at most 120 seconds total");
            Chord chord{ms * (rate / 1000), {}};
            while (row >> std::ws && !row.eof())
            {
                int key;
                auto& keys = chord.notes;
                if (!(row >> key) || key < 0 || key > 127 || keys.size() >= limit
                    || std::find(keys.begin(), keys.end(), key) != keys.end())
                    throw std::runtime_error("Each chord takes 1 to 32 distinct MIDI keys in [0,127]");
                keys.push_back(key);
            }
            if (chord.notes.empty())
                throw std::runtime_error("Missing MIDI notes");
            song.frames += chord.frames;
            song.voices = std::max(song.voices, static_cast<int>(chord.notes.size()));
            song.chords.push_back(std::move(chord));
        }
        if (song.chords.empty())
            throw std::runtime_error("Empty score");
        return song;
    }

    std::vector<int> partition(int workers) const
    {
        const int groups = std::min(voices, workers);
        std::vector<int> cut(workers + 1, voices);
        cut[0] = 0;
        if (!release)
        {
            for (int k = 1; k < groups; ++k)
                cut[k] = k * (voices / groups) + std::min(k, voices % groups);
            return cut;
        }

        std::vector<int> cost(voices + 1);
        for (const auto& chord : chords)
            for (size_t i = 1; i <= chord.notes.size(); ++i)
                cost[i] += chord.frames;
        for (int i = 1; i <= voices; ++i)
            cost[i] += cost[i - 1];

        const int infinity = std::numeric_limits<int>::max();
        std::vector<std::vector<int>> best(groups + 1, std::vector<int>(voices + 1, infinity));
        auto split = best;
        best[0][0] = 0;
        for (int g = 1; g <= groups; ++g)
            for (int end = g; end <= voices; ++end)
                for (int start = g - 1; start < end; ++start)
                {
                    const int load = std::max(best[g - 1][start], cost[end] - cost[start]);
                    if (load < best[g][end])
                    {
                        best[g][end] = load;
                        split[g][end] = start;
                    }
                }
        for (int g = groups; g > 0; --g)
            cut[g - 1] = split[g][cut[g]];
        return cut;
    }
};

class Part
{
    juce::Synthesiser synth;
    std::vector<juce::MidiBuffer> events;
    int count;

public:
    juce::AudioBuffer<float> audio;

    Part(const Music& song, int first, int last, int channels = 1)
        : events((song.frames + block - 1) / block), count(last - first), audio(channels, song.frames)
    {
        audio.clear();
        synth.addSound(new SineSound());
        for (int i = 0; i < count; ++i)
            synth.addVoice(new SineVoice());
        synth.setCurrentPlaybackSampleRate(rate);
        synth.setMinimumRenderingSubdivisionSize(1, true);

        const float level = std::min(0.11f, 0.88f / song.voices);
        int pos = 0;
        for (const auto& chord : song.chords)
        {
            const int off = pos + chord.frames - 55 * (rate / 1000);
            for (int i = first; i < std::min(last, static_cast<int>(chord.notes.size())); ++i)
            {
                int key = chord.notes[i];
                events[pos / block].addEvent(juce::MidiMessage::noteOn(1, key, level), pos);
                if (song.release)
                    events[off / block].addEvent(juce::MidiMessage::noteOff(1, key), off);
            }
            pos += chord.frames;
        }
    }

    void render()
    {
        synth.allNotesOff(0, false);
        audio.clear();
        if (count == 0)
            return;
        const int frames = audio.getNumSamples();
        for (int pos = 0; pos < frames; pos += block)
            synth.renderNextBlock(audio, events[pos / block], pos, std::min(block, frames - pos));
    }
};
