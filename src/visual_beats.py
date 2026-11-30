"""Split automatic visual beats at word boundaries without touching recorded audio."""
import copy
import math


def prepare(script, voice, total, target_seconds=3.0):
    script, voice = copy.deepcopy(script), dict(voice)
    original = script["sentences"]
    timings = voice["sentences"]
    if len(original) != len(timings):
        raise ValueError("Every narration sentence needs a timing")
    sentences, beats = [], []
    for index, (sentence, timing) in enumerate(zip(original, timings)):
        end = timings[index + 1]["start"] if index + 1 < len(timings) else total
        tokens = sentence["text"].split()
        words = [w for w in voice["words"] if timing["start"] <= w["start"] < timing["end"]]
        # Keep the opening intact: a slow hook must still fail its review.
        duration = end - timing["start"]
        count = 1 if index == 0 or duration <= 5.0 else max(1, math.ceil(duration / target_seconds))
        count = min(count, len(tokens))
        # Alignment can differ for expanded years/numbers. Preserve that sentence
        # rather than inventing text-to-audio alignment.
        if len(tokens) != len(words):
            count = 1
        cuts = [0]
        for j in range(1, count):
            target = timing["start"] + j * duration / count
            candidates = range(cuts[-1] + 1, len(tokens) - (count - j) + 1)
            cuts.append(min(candidates, key=lambda k: abs(words[k]["start"] - target)))
        cuts.append(len(tokens))
        for part, (a, b) in enumerate(zip(cuts, cuts[1:])):
            start = timing["start"] if part == 0 else words[a]["start"]
            stop = timing["end"] if part == count - 1 else words[b]["start"]
            text = " ".join(tokens[a:b])
            sentences.append(dict(sentence, text=text, narration_sentence=index))
            beats.append(dict(timing, text=text, start=start, end=stop))
    script["narration_sentences"] = original
    script["sentences"] = sentences
    voice["sentences"] = beats
    return script, voice
