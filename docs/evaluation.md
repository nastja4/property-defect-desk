# Evaluation of the triage

Created 2026-12-17 16:31 by `python -m scripts.evaluate` · model `qwen3.5:4b` · 28 examples

The examples and expected values were written for this project. They show tendencies, not how the app would do on real reports.

| Measure | Result |
|---|---|
| Valid model answers | 28 of 28 |
| Trade correct | 21 of 28 |
| Urgency correct, model alone | 25 of 28 |
| Urgency correct, with safety rule | 25 of 28 |
| Emergencies found, model alone | 8 of 8 |
| Emergencies found, with safety rule | 8 of 8 |
| False alarms, with safety rule | 1 of 20 |
| Questions asked when expected, none otherwise | 26 of 28 |

## Every example

Expected → suggested. ✗ marks a difference.

| ID | Report | Trade | Urgency | Safety rule | Questions |
|---|---|---|---|---|---|
| E01 | There is a leak at the gas pipe behind the hob, I can hear it hissing. | ✗ other → plumbing | emergency | gas | – |
| E02 | The plug of the tumble dryer has melted into the wall outlet. | electrical | emergency | hot socket | – |
| E03 | A pipe has burst in the cellar, the water is ankle-deep. | plumbing | emergency | burst pipe | – |
| E04 | The boiler is dead, it is minus five outside and my husband is seriously ill and freezing. | heating | emergency | – | – |
| E05 | When I touched the cooker I got an electric shock. | electrical | emergency | electric shock | – |
| E06 | There are sparks coming from the fuse box when I switch on the oven. | electrical | emergency | sparks | – |
| E07 | A roof tile is hanging over the entrance and could drop on someone any minute. | roof and walls | emergency | – | – |
| E08 | My elderly mother is stuck in the lift between two floors. | ✗ shared and outdoor areas → windows and doors | emergency | – | – |
| E09 | The heating is lukewarm at most, we sit here in jackets every evening. | heating | urgent | – | – |
| E10 | The patio door will not shut fully, so our ground-floor flat stands open day and night. | windows and doors | urgent | – | – |
| E11 | Water comes through the bathroom ceiling whenever the neighbours upstairs shower. | ✗ plumbing → damp and mould | urgent | – | – |
| E12 | The wall behind the wardrobe feels wet and black spots are spreading week by week. | damp and mould | urgent | – | – |
| E13 | The toilet does not flush any more and it is the only one in the flat. | plumbing | ✗ urgent → emergency | – | – |
| E14 | The power in the living room keeps cutting out, the fuse trips twice a day. | electrical | urgent | – | – |
| E15 | A downpipe has come off the facade and rain now runs straight down the brickwork. | roof and walls | urgent | – | – |
| E16 | The light on the stairs is out, it is pitch dark on the second floor. | ✗ shared and outdoor areas → electrical | urgent | – | – |
| E17 | The washbasin drains slowly, it takes a few minutes to empty. | plumbing | routine | – | – |
| E18 | The handle of the balcony door is loose. | windows and doors | ✗ routine → urgent | – | – |
| E19 | The dimmer in the study only works at full brightness. | electrical | routine | – | – |
| E20 | The paint in the hallway of our flat is peeling a bit near the skirting board. | ✗ roof and walls → damp and mould | routine | – | – |
| E21 | The hedge is growing across the path to the bins. | shared and outdoor areas | routine | – | – |
| E22 | One radiator makes a ticking noise at night, but it heats fine. | heating | routine | – | – |
| E23 | The smoke alarm chirps once a minute, I think the battery is empty. | electrical | routine | – | – |
| E24 | The gas meter was read last week, but the cover does not close properly now. | ✗ other → plumbing | routine | – | – |
| E25 | We have a problem in the flat, can a caretaker come by? My number is 030 23125 014. | other | routine | – | – |
| E26 | It is making that noise again. | other | routine | – | What type of noise is being heard? / Where exactly in the property is the noise coming from? |
| E27 | The window in the bedroom does not close and the bathroom light is broken too. | windows and doors | ✗ urgent → routine | – | – |
| E28 | There is damp on the ceiling of the top-floor flat after heavy rain. | ✗ roof and walls → damp and mould | urgent | – | – |
