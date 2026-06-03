import asyncio
from pipelines.idea2video_pipeline import Idea2VideoPipeline


# SET YOUR OWN IDEA, USER REQUIREMENT, AND STYLE HERE
idea = \
    """
A promotional video for a luxury sunset dinner cruise in Goa, India. As the
golden sun dips toward the horizon over the Arabian Sea, a sleek white cruise
boat decked with warm fairy lights glides along the calm Mandovi River past
swaying palms and the Goan coastline. On the open upper deck, elegantly dressed
guests are welcomed with garlands and a tropical welcome drink. They settle at
candle-lit tables set with fine cloth and flowers, savouring a lavish buffet of
fresh Goan seafood, grilled prawns, and local curries. A live band plays
soulful music while couples and families laugh, toast with sparkling drinks, and
dance under string lights as the sky turns from orange to deep purple. The
camera lingers on smiling faces, clinking glasses, the glittering city lights of
Panaji reflecting on the water, and a graceful dancer performing a traditional
Goan folk dance. The video ends on the cruise gliding into the starlit night
with the tagline feeling of an unforgettable evening on the water.
"""
user_requirement = \
    """
An upbeat, family-friendly promotional / advertisement video. Do not exceed 3
scenes (arrival & welcome aboard; the dinner, music and dancing at sunset; the
night-time finale). Each scene should be no more than 5 shots. Keep the mood
warm, romantic, and aspirational to make viewers want to book the cruise.
"""
style = "Cinematic, vibrant, warm golden-hour lighting, luxury travel advertisement"


async def main():
    pipeline = Idea2VideoPipeline.init_from_config(
        config_path="configs/idea2video.yaml")
    await pipeline(idea=idea, user_requirement=user_requirement, style=style)

if __name__ == "__main__":
    asyncio.run(main())
