# Argus: demo video script

Eight scenes, English voiceover, about 2:40. The screen recording and the voiceover are produced from this
text: `tools/demo_scenes.json` holds the narration, `tools/record_demo.js` drives the running dashboard scene
by scene and records the screen, `tools/build_demo.py` joins the frames and the voice clips into
`work/demo/argus_demo.mp4`.

The voice is synthesised (ElevenLabs, voice "Daniel"). The recording is the real dashboard running in Docker,
driven by a script; nothing is mocked.

| # | On screen | Voiceover (English) | Перевод для команды |
|---|---|---|---|
| 1 | Вся территория на карте, медленное приближение | This is Argus. Between August 2023 and August 2025, a fifth of the New Tashkent pilot area looks changed on satellite images. Most of that is farming. No inspection team can visit seven and a half thousand sites. | Это Argus. С августа 2023 по август 2025 пятая часть пилотной зоны Нового Ташкента выглядит на снимках иначе. В основном это сельское хозяйство. Ни одна инспекция не объедет семь с половиной тысяч участков. |
| 2 | Курсор идёт по строкам очереди слева | Argus turns this into a review queue. One thousand sixty-seven sites where vegetation was lost and never came back are ranked first. Each row shows what is there, since when the ground is bare, and how large the site is. | Argus превращает это в очередь на проверку. 1 067 участков, где зелень исчезла и не вернулась, идут первыми. В каждой строке: что там, с какого времени земля голая и какая площадь. |
| 3 | Открываем участок 2, запускаем ленту кадров | We open site two. The film strip shows the same place on five dates. In 2022 it is a field. By late 2026 it is a block of apartment buildings. The outline comes from our detection on Sentinel-2. | Открываем участок два. Лента показывает одно и то же место на пять дат. В 2022 году это поле. К концу 2026-го — квартал многоэтажек. Контур получен нашим обнаружением по Sentinel-2. |
| 4 | Курсор по графику, затем вид «Зелень: до и после» со шторкой | Why trust it? Under the map is the greenness of this site on one hundred and forty-eight Sentinel-2 dates. Every summer it turns green. Since December 2024 it is bare, and it never returned. Two images cannot tell a harvested field from a cleared site. The time series can. | Почему этому можно верить? Под картой — зелень на участке по 148 датам Sentinel-2. Каждое лето она появляется. С декабря 2024 года земля голая, и зелень не вернулась. Два снимка не отличат убранное поле от расчищенной площадки. Временной ряд отличит. |
| 5 | Карточка справа: «Было и стало», описание, рекомендация, «Запланировать выезд» | The site card tells the inspector what to do. Before and after photos with their capture dates, a short AI reading, clearly labelled, and a rule-based next step. One click plans a visit, and the visit list exports as a file for the field team. | Карточка участка говорит инспектору, что делать. Снимки до и после с датами съёмки, короткое описание от ИИ с явной пометкой и рекомендация по правилам. Одним нажатием планируется выезд, а список выездов выгружается файлом. |
| 6 | Вкладка «3D-досье», воспроизведение дат, облёт | As an extra view, the 3D dossier. The ground is a real archive photo, the glowing outline is our detection, and buildings are outlined by the Segment Anything model. Heights are an AI estimate, not a measurement. This view takes no part in finding or ranking sites. | Дополнительный вид — 3D-досье. Земля — настоящий архивный снимок, светящийся контур — наше обнаружение, здания обведены моделью Segment Anything. Высоты — оценка ИИ, не измерение. В поиске и ранжировании этот вид не участвует. |
| 7 | Вкладка «Бенчмарки», курсор по строкам таблицы | How good is it? On identical terms, spectral angle alone flags forty-six percent of the area, with four false positives. Argus step one finds nine of ten reference changes with one false positive. The confirmed tier is two point four percent of the area, with none. This is a sample check on twenty-six points, not area-wide accuracy. | Насколько это хорошо? На одинаковых условиях один спектральный угол отмечает 46% территории и даёт четыре ложных срабатывания. Шаг один Argus находит девять из десяти эталонных изменений при одном ложном. Подтверждённый уровень — 2,4% территории, ложных нет. Это сверка на 26 точках, не точность по всей территории. |
| 8 | Вкладка «Как это работает», затем возврат в очередь | No neural network draws the outlines: four rule steps, with every threshold in one place in the code. One Docker command reproduces everything. Every site is marked requires review: imagery shows physical change, not whether work is approved. Argus: which sites to visit first. | Контуры не рисует нейросеть: четыре шага на правилах, все пороги в одном месте кода. Одна команда Docker воспроизводит всё. Каждый участок помечен «требует проверки»: снимки показывают физическое изменение, а не то, разрешены ли работы. Argus: какие участки проверять первыми. |

## Re-making the video

1. Start the dashboard: `docker compose up` (wait until the `frames` job has finished, so the map is sharp).
2. Voice clips, one per scene, go to `work/demo/voice_fit/<scene id>.wav`; their lengths in seconds, in scene
   order, go to `work/demo/durations.json`. Without them the scene lengths are estimated from the word count.
3. `node tools/record_demo.js http://127.0.0.1:8000 work/demo` (needs Node.js with Playwright).
4. `python3 tools/build_demo.py work/demo` (needs ffmpeg).
