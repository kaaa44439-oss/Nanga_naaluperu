def calculate_sm2(quality, repetitions, interval, ease_factor):

    if quality < 3:
        repetitions = 0
        interval = 1

    else:
        if repetitions == 0:
            interval = 1
        elif repetitions == 1:
            interval = 6
        else:
            interval = round(interval * ease_factor)

        repetitions += 1

    ease_factor = ease_factor + (
        0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)
    )

    if ease_factor < 1.3:
        ease_factor = 1.3

    return repetitions, interval, ease_factor