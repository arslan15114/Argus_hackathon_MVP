# Argus: полная подготовка к вопросам жюри

Для того, кто отвечает на Q&A. Объяснения по-русски, готовые ответы по-английски, потому что вопросы и
ответы на защите идут на английском. Все числа и пороги сверены с кодом и файлами в `outputs/`.

**Как пользоваться.** Разделы 1–2 выучить наизусть. Разделы 3–10 прочитать два раза, чтобы понимать.
Раздел 11 (банк вопросов) проговорить вслух по-английски. Раздел 12 держать открытым во время живого показа.

**Правило ответа.** Одна фраза и одно число, 15–20 секунд. Не знаешь — так и скажи и назови, как это
можно проверить. Не спорь: «Good point, that is a known limit, because…».

---

## 1. Проект за 30 секунд

**По-русски.** Argus помогает строительным и кадастровым инспекторам решить, какие участки проверять
первыми. Мы берём открытые снимки Sentinel-2, находим места, где земля была зелёной, стала голой и
больше не зазеленела, ставим дату начала и выстраиваем участки в очередь. Каждый участок имеет статус
«требует проверки». Законность работ по снимкам определить нельзя, и мы этого не делаем.

**In English (say this).**
> Argus helps construction and cadastral inspectors decide which sites to visit first. It compares two
> Sentinel-2 images, confirms each change with a 149-scene time series, dates it and ranks it. On the
> organisers' 26 validation points it supports 9 of 10 reference changes with one false positive. Every
> site is marked "requires review": imagery shows physical change, not whether work is approved.

**Главная идея одной фразой.** Два снимка замечают изменение, но не отличают убранное поле от
стройплощадки. Временной ряд отличает: на поле зелень возвращается каждый год, на площадке — нет.

---

## 2. Числа, которые нужно знать наизусть

| Что | Число |
|---|---|
| Пилотная зона | 527 км², Новый Ташкент |
| Два снимка задания | 17 августа 2023 и 16 августа 2025, Sentinel-2B L2A, 10 м |
| Временной ряд | 149 сцен Sentinel-2, январь 2022 – ноябрь 2026, одна на декаду |
| Шаг 1 (только два снимка) | 7 551 участок, 10 288 га, 19,5% территории |
| Вся очередь | 9 139 участков, 10 215 га |
| Уровень 1, подтверждённые | 1 067 участков, 1 250 га, 2,4% территории |
| Уровень 2, низкий приоритет | 8 072 участка: 5 253 «снова зелёное», 2 819 «и раньше голо» |
| Уверенность на уровне 1 | 614 высокая, 259 средняя, 194 неопределённая |
| Сверка на 26 точках, вся очередь | 9 подтверждено, 1 ложное, 1 пропуск, 9 верно без изменений, 6 неясных |
| Сверка, только уровень 1 | 2 подтверждено, 0 ложных, 8 пропусков, 10 верно, 6 неясных |
| Минимальный участок | 1 000 м² = 10 пикселей |
| Скорость | обнаружение около 10 с; проверка точки 4 с; весь конвейер 4 мин 12 с |

---

## 3. Данные

| Данные | Для чего | Откуда | Лицензия |
|---|---|---|---|
| Sentinel-2B L2A, две сцены, 6 каналов | Шаг 1: сравнение двух дат | Пакет данных организаторов | Copernicus, открытые |
| Sentinel-2 L2A, 149 сцен (красный, ближний ИК, маска облаков) | Шаг 2: подтверждение и дата начала | Каталог Earth Search, облачные файлы на AWS | Copernicus, открытые |
| Граница пилотной зоны | Маска территории | Пакет данных | — |
| Дороги OpenStreetMap | Только расстояние до крупной дороги в приоритете | Пакет данных | ODbL |
| 8 точек разработки, 26 проверочных | Подбор порогов; сверка | Пакет данных | — |
| Субметровые снимки Esri World Imagery (Maxar, Vantor) | Только показ: резкая карта, «было и стало», 3D | Архив Esri Wayback | Условия Esri, в репозиторий не выложены |

Что важно:

- **Сами мы ничего не снимаем.** Все данные готовые и открытые, кроме снимков Esri для показа.
- **Здания из OpenStreetMap не используются.** «Нет в OSM» никогда не считается признаком стройки.
- **Пакет данных в репозиторий не выложен**, как и требуют правила.
- **Сетка одна для всего**: 2359 × 2234 пикселя по 10 м, проекция EPSG:32642 (UTM, зона 42N).
- **Наш ряд совпадает с пакетом.** Сцену 17.08.2023 мы скачали сами и сравнили с пакетом: медианная
  разница NDVI 0,001.

---

## 4. Алгоритм по шагам

Обучаемой модели в обнаружении нет. Это правила с порогами, все пороги лежат в словаре `PRM` в
начале `src/detect.py`.

### Шаг 0. Какие пиксели вообще рассматриваются

Пиксель участвует, если он внутри границы зоны, на обеих датах не облако и не тень (по маске SCL
спутника, исключены классы 0, 1, 3, 8, 9, 10, 11) и не вода на обеих датах.

### Шаг 1. Два снимка: изменилась ли поверхность

Пиксель проходит, если одновременно:

- **спектральный угол между двумя датами ≥ 6°.** Шесть каналов снимка — это вектор. Угол между
  векторами двух дат показывает, насколько изменился «цвет» поверхности. Он не зависит от яркости,
  поэтому тень, дымка и разное освещение его почти не меняют. На точках разработки без изменений угол
  не больше 2,7°, с изменениями — от 8,2°;
- **NDVI на втором снимке ≤ 0,30**, то есть в 2025 году там нет растительности.

NDVI = (ближний ИК − красный) / (ближний ИК + красный). Густая зелень даёт 0,6–0,9, голая земля и
асфальт около 0,1.

Результат шага 1: 7 551 участок, 19,5% территории. Большая часть — пашня: поле убрано на одну дату и
зелёное на другую.

### Шаг 2. Временной ряд: вернулась ли зелень

Для каждого пикселя по 149 датам считается **сезонный пик** за каждый год: второе по величине значение
NDVI с марта по октябрь (нужно минимум 3 наблюдения). Второе, а не первое, чтобы один случайный выброс
не обманул.

Пиксель **подтверждён**, если одновременно:

- пик до изменения ≥ 0,45 (берётся больший из 2022 и 2023 годов): земля была зелёной;
- пик 2026 года ≤ 0,35: зелень не вернулась;
- падение пика ≥ 0,25.

Откуда пороги: точка разработки DEV-04 (настоящая расчистка) имеет пик 2026 года 0,10; DEV-03 (пашня,
хотя помечена как стройка) — 0,85.

Как собран ряд (`src/fetch_series.py`, `src/build_cube.py`, `src/features.py`):

- на каждую декаду берётся самая безоблачная сцена, сцены с облачностью больше 25% над зоной пропускаются;
- две мутные сцены отброшены проверкой качества;
- облака, тени и снег по маске SCL исключаются попиксельно.

### Шаг 3. Участки и два уровня

Соседние прошедшие пиксели склеиваются в участки: соседство по 8 направлениям (сторона или угол).
Участки меньше 10 пикселей (1 000 м²) отбрасываются. Оба правила заданы условием задачи.

- **Уровень 1, «подтверждённые»**: прошли шаги 1 и 2. В очереди идут первыми.
- **Уровень 2, «низкий приоритет»**: прошли только шаг 1. Делятся на «снова зелёное» (пик 2026 выше
  0,35, скорее всего пашня) и «и раньше голо» (зелени не было и до первого снимка, ряд ничего
  подтвердить не может).

Уровень 2 не выбрасывается, а ставится ниже. Это решение принято сознательно: см. раздел 8.

### Шаг 4. Дата начала

Для каждого подтверждённого пикселя ищется **точка перелома** в ряду NDVI: момент, который лучше всего
делит ряд на два отрезка с разным средним уровнем (до и после), причём после должно быть ниже.
Минимальная длина отрезка — 4 наблюдения. Код: `src/dating.py`.

Дата участка — медиана дат его пикселей. Разброс показываем как диапазон от 10-го до 90-го процентиля.
Точность — порядка нескольких недель, потому что ряд идёт с шагом в декаду. Это дата расчистки земли,
а не первого бетона.

### Шаг 5. Приоритет

Балл от 0 до 1, сумма четырёх частей:

| Часть | Вес | Как считается |
|---|---:|---|
| Площадь | 0,35 | логарифм: 0,1 га → 0, 100 га → 1 |
| Давность | 0,30 | 1, если расчистка прямо перед вторым снимком; 0, если за 24 месяца и раньше или вне окна |
| Потеря зелени | 0,20 | насколько пик до изменения выше 0,45 |
| Близость дороги | 0,15 | 1 у крупной дороги, 0 в километре и дальше |

Веса — экспертное решение, а не результат обучения: данных для обучения весов нет. Их можно поменять
в `PRM` за минуту. У каждого участка в очереди записано, из чего сложился его балл.

Уровень 2 ранжируется внутри себя: сначала «и раньше голо», затем «снова зелёное», внутри каждой группы по площади и близости дороги. Его баллы всегда ниже минимального балла уровня 1.

### Уверенность и тип

- **Высокая**: расчистка началась между двумя снимками, и пик 2026 года ≤ 0,25.
- **Средняя**: остальные подтверждённые.
- **Неопределённая**: расчистка началась раньше чем за 60 дней до первого снимка. Нужно проверить, что
  работы продолжались в 2023–2025 годах.
- Тип «земляные работы» ставится, если индекс голой почвы на втором снимке ≥ 0,05.

---

## 5. Контуры: как они рисуются

**Контуры не рисует нейросеть.** Контур — это внешний край склеенных пикселей шага 3, переведённый в
многоугольник функцией `rasterio.features.shapes` в `src/detect.py`.

- Настоящий контур идёт **ступеньками по 10 м**, потому что это край пикселей.
- На резкой карте и в 3D контур **сглажен только для показа** (срезание углов, два прохода).
  В файлах `candidate_sites.gpkg` и `review_queue.geojson` остаются точные пиксели.
- В виде «Зелень: до и после» контур показан без сглаживания, ступеньками.
- **Жёлтый** — все подтверждённые участки, **голубой** — выбранный.
- Контур отмечает, где изменилась поверхность. Это **не граница земельного участка** из кадастра.
- Самый большой участок, CHG-0001 (465 га), — это ядро Нового Ташкента. Он один, потому что по правилу
  группировки все его пиксели соприкасаются. Его рекомендуется разбирать по очередям.

---

## 6. 3D-досье

**Дополнительная визуализация. В поиске и ранжировании не участвует.** Есть у 59 участков из первых 60.

| Слой | Откуда | Факт или оценка |
|---|---|---|
| Земля | Архивный субметровый снимок (0,3–0,5 м) на выбранную дату, до пяти дат с 2022 года | Факт. Дата съёмки из метаданных снимка |
| Светящийся контур | Участок из раздела 5, поднятый «стенкой» и сглаженный | Факт обнаружения; форма сглажена |
| Здания | Модель Segment Anything (ViT-H) обводит объекты на последнем снимке | Результат модели, не проверен |
| Высота | ИИ-модель оценила число этажей по снимку; рисуем этажи × 3,2 м | **Оценка, не измерение** |

Как отбираются здания (`src/buildings_sam.py`): Segment Anything выдаёт все маски на снимке. Мы
оставляем только похожие на крышу: площадь 60–6 000 м², не уже 5 м, не вытянутее чем 8 к 1, внутри
контура участка, не цвета грунта. Почти прямоугольные маски заменяются прямоугольником, остальные
упрощаются и выравниваются по главному направлению. Итог: 63 контура на 12 участках.

Чего в 3D нет: рельефа, настоящей формы крыш, измеренных высот. Это не фотограмметрия и не лидар.

Почему на многих участках только грунт: алгоритм ловит расчистку земли, то есть начало работ. Из первых
60 участков ИИ описал 15 как стройку зданий, 23 как земляные работы, 7 как дороги, по одному как
покрытие и карьер, 11 как пашню, 2 как неясные.

---

## 7. Что делает ИИ, а что нет

| Компонент | Что делает | Влияет на результат | Статус |
|---|---|---|---|
| Детектор на правилах | Участки, уровни, дата, приоритет | Да | Не ИИ. Тот же вход всегда даёт тот же выход |
| «Что сделать» в карточке | Рекомендация инспектору | Нет | Не ИИ: правило по давности, размеру и уровню |
| Segment Anything (Meta, ViT-H) | Контуры зданий в 3D | Нет | Не проверено |
| Мультимодальная модель (Claude) | Описание снимков для 60 участков, оценка этажности | Нет | Помечено «прочтение ИИ», экспертом не проверено |
| ElevenLabs | Голос в демо-ролике | Нет | Указано в README |
| ИИ-ассистент для кода (Claude) | Код, документация, переводы, запись ролика | Нет | Указано в README |

Что сделала команда: выбрала направление (история участка вместо двух снимков, два уровня очереди,
досье), проверяла результаты и отвечает за них.

Почему правила, а не нейросеть: у нас 8 точек разработки и 26 проверочных. На таком объёме сеть не
обучить, а чужая готовая сеть — «чёрный ящик», который не объяснить инспектору. Правило можно
прочитать, проверить и поменять.

---

## 8. Проверка и бенчмарки

### Как считается сверка

Правило организаторов: точка считается отмеченной, если она внутри участка или в 10 м от него.
Пять категорий: подтверждено (эталон «стройка», отмечено), ложное (эталон «без изменений», отмечено),
пропущено (эталон «стройка», не отмечено), верно без изменений, неясные.

Пороги подбирались только по 8 точкам разработки. 26 проверочных точек в настройке не участвовали.

### Наш результат

- **Вся очередь: 9 / 1 / 1 / 9 / 6.**
- Ложное срабатывание — VAL-20: точка в 10 м от участка уровня 2 «снова зелёное».
- Пропуск — VAL-06: по нашему разбору, изменение там происходит после второго снимка.
- **Только уровень 1: 2 / 0 / 8 / 10 / 6.**

### Почему уровень 1 «пропускает» 8 точек и почему мы этого не прячем

Семь эталонных «строек» лежат в уровне 2. По нашему разбору субметровых снимков и рядов четыре из них
(VAL-07…10) — пашня, одна без видимых изменений, одна — расширение дороги, одна — настоящее изменение
на земле, которая и раньше была голой. **Это наше чтение снимков, не экспертное.** Метки организаторов
тоже помечены как не проверенные экспертом.

Поэтому мы не выбрасываем уровень 2, а ставим его ниже: инспектор сначала видит 2,4% территории без
ложных срабатываний, а всё остальное остаётся в очереди.

### Сравнение с простыми методами (одинаковые условия)

| Метод | Доля территории | Подтверждено | Ложные | Пропущено |
|---|---:|---:|---:|---:|
| Пример организаторов (не пересчитывался) | 21,2% | 7 | 0 | 3 |
| Разность NDVI, порог 0,15 | 21,2% | 9 | 2 | 1 |
| Величина вектора изменений, порог 0,082 | 48,8% | 10 | 4 | 0 |
| Спектральный угол, порог 6° | 46,0% | 10 | 4 | 0 |
| Argus, шаг 1 | 19,5% | 9 | 1 | 1 |
| Argus, уровень 1 | 2,4% | 2 | 0 | 8 |
| Вся очередь Argus | 19,4% | 9 | 1 | 1 |

Одинаковые условия — это та же маска, та же группировка, то же правило сопоставления. Пороги базовых
методов выставлены одним правилом по 8 точкам разработки.

Честные выводы:

- Простые методы находят всё, но отмечают почти половину территории.
- Наш шаг 1 находит 9 из 10 при одном ложном на пятой части территории.
- По этим цифрам вся очередь равна шагу 1. Польза временного ряда — порядок и даты — этой сверкой
  не измеряется.
- **Это сверка на 26 точках. Точностью системы по всей территории её называть нельзя.**

---

## 9. Платформа

Статическая страница без серверной части: карта на Leaflet, 3D на three.js, обе библиотеки и шрифты
лежат внутри приложения. Три языка: английский, русский, узбекский.

| Вкладка | Что там |
|---|---|
| Очередь | Рабочий экран: список, карта, карточка участка |
| 3D-досье | Отдельный дополнительный вид для 59 участков |
| Бенчмарки | Таблица сравнения, ИИ-компоненты, скорость; кнопка к 26 точкам на карте |
| Как это работает | Четыре шага, как появляется контур, модели, параметры, ограничения |

**Экран очереди.** Слева строки: миниатюра, что там, с какого месяца голо, площадь. В центре карта в
двух видах: «Таймлапс» (резкая карта на пять дат, лента кадров) и «Зелень: до и после» (лето 2023
против лета 2026, зелёное — растительность, песочное — голая земля). Под картой график зелени участка
по датам. Справа карточка: вывод, «было и стало», описание ИИ, рекомендация, приоритет, кнопки
«Запланировать выезд» и «Не стройка», выгрузка списка выездов.

**Резкая карта.** Снимки Esri на пять дат скачиваются один раз службой `frames` и лежат на диске,
поэтому карта работает без интернета. Подпись под кадром — дата выпуска архива, не дата съёмки.
Если подложки нет, карта берёт снимки из сети, а без сети показывает Sentinel-2.

---

## 10. Воспроизводимость

- Репозиторий публичный: `github.com/arslan15114/Argus_hackathon_MVP`.
- Запуск: `docker compose up --build`, затем `http://localhost:8000`.
- Версии библиотек закреплены в `constraints.txt`.
- Повторный расчёт в контейнере совпадает с опубликованными `review_queue.csv`, `summary_metrics.csv`
  и `validation_results.csv` байт в байт.
- Проверка любой точки: `docker compose run --rm argus inspect ШИРОТА ДОЛГОТА` — 4 секунды.
- Бенчмарк: `docker compose run --rm argus benchmark`.
- Для пересчёта нужен пакет данных организаторов в папке `data/`.

Найденная и исправленная ошибка (хороший пример для вопроса «что было трудно»): в шести сценах
радиометрическая поправка +1000 снималась дважды, зимний NDVI завышался, и даты начала съезжали к
марту 2025 года. Теперь решение принимается по самим данным, а не по флагу в метаданных.

---

## 11. Банк вопросов: готовые ответы

### Шесть вопросов из тренинга организаторов

**"Can you run this live on another date or area right now?"**
> Yes. `docker compose run --rm argus inspect LAT LON` checks any point of the area in four seconds and
> prints which rules fired. The timelapse shows five dates, and re-running detection with a changed
> threshold takes about thirty seconds. A new area needs its own Sentinel-2 download first.

**"How did you count false positives and missed detections?"**
> With the challenge rule: a point is flagged if it is inside a site or within ten metres of one. That
> gives nine supported, one false positive and one missed. The false positive, VAL-20, is next to a
> field that changed. The missed one, VAL-06, changes after the second image.

**"Why this satellite dataset and method over a simpler baseline?"**
> We ran the simpler baselines on identical terms. Spectral angle alone flags 46 percent of the area
> with four false positives. Our first step flags a fifth with one. The time series then gives what two
> images cannot: a confirmed tier of 2.4 percent of the area and a start date for every site.

**"Which parts were AI-assisted, and what did you write?"**
> Detection, dating and ranking are plain rules, no trained model. AI is used for three labelled extras:
> Segment Anything outlines buildings in 3D, a vision-language model describes the top sixty sites, and
> the demo voice is synthesised. The code was written with an AI coding assistant, which the README
> discloses. We chose the approach, reviewed the results and are responsible for them.

**"What breaks your method?"**
> Three things. Building on land that was already bare: there is no vegetation to lose, so it stays in
> the lower tier; the fix is Sentinel-1 radar. Confirmation needs one growing season after the change.
> And sites under one thousand square metres are below the mapping unit.

**"How would an Uzbek agency or planner actually use this?"**
> As a quarterly work list. An inspector opens the queue, sees the confirmed sites first with a start
> date and a suggested next step, plans visits and exports the list for the field team. Their own
> approval register stays the source of truth; Argus only says where to look.

### Метод

**"What model draws the site boundaries?"**
> None. A boundary is the outer edge of pixels that passed two rules: the surface changed between the
> two images, and vegetation did not come back in 149 dates. Neighbouring pixels are joined and the edge
> becomes a polygon.

**"Why are the outlines smooth if the pixel is ten metres?"**
> Smoothing is for display only. The exported GeoPackage keeps the exact ten-metre pixels.

**"Isn't this just NDVI thresholding?"**
> NDVI differencing is one of our baselines: it flags more area and gives two false positives. We use
> spectral angle over six bands for the two dates, and then the seasonal behaviour over five years,
> which a single threshold cannot capture.

**"Why spectral angle?"**
> It measures the change in the shape of the spectrum, not its brightness, so haze, shadow and
> illumination affect it much less. Unchanged development points are under 2.7 degrees, changed ones
> above 8.2.

**"Why no deep learning?"**
> We have 8 development points and 26 validation points. That cannot train a network, and a pretrained
> black box could not be explained to an inspector. Every rule here can be read and changed.

**"How were the thresholds chosen?"**
> On the eight development points and physical reasoning only. The 26 validation points were never used
> for tuning. All thresholds sit in one dictionary at the top of `src/detect.py`.

**"How do you date the start?"**
> For each pixel we find the change point that best splits its NDVI series into a higher and a lower
> segment. The site date is the median over its pixels, with the 10th to 90th percentile as the range.
> It dates the clearing of vegetation, not the first concrete.

**"How accurate is the date?"**
> A few weeks at best: the series has one scene per ten days. We have no ground truth for dates, so we
> report a range, not an accuracy.

**"How does the ranking work? Why these weights?"**
> Four parts: area 0.35, recency 0.30, loss of green land 0.20, distance to a major road 0.15. The
> weights are an expert choice, not learned, because there is nothing to learn them from. Each site
> shows how its score is composed, and the weights can be changed in one place.

**"You use images from 2026. The task is 2023 to 2025."**
> The two-date comparison of the task is our first step, unchanged. The extra open Sentinel-2 scenes
> confirm it. The cost is honest: a change needs one growing season to be confirmed, and until then it
> sits in the lower tier.

**"So you cannot detect in real time?"**
> Step one works as soon as the second image exists. Confirmation takes one season. Both tiers are in
> the queue, so nothing waits to be shown.

**"What about clouds?"**
> We take the least cloudy scene of every ten days, mask clouds and shadows per pixel with the scene
> classification, and use the second-highest seasonal value, so one bad observation cannot decide.

**"Site one is 465 hectares. Is that one site?"**
> By the grouping rule, yes: all its pixels touch. It is the New Tashkent core. The card advises a desk
> review first and visits by phase.

**"Why a minimum of one thousand square metres and eight-connectivity?"**
> Both are the challenge defaults.

### Проверка

**"What is your accuracy?"**
> Nine of ten reference changes supported with one false positive on the organisers' sample. That is a
> check on 26 points, not area-wide accuracy, and we do not claim one.

**"Your confirmed tier finds only two of ten."**
> Correct, and we show that number. Seven reference changes sit in the lower tier. By our reading of
> sub-metre imagery four of them are cropland, but that reading is ours, not an expert's. So we do not
> drop that tier: it stays in the queue, ranked below.

**"How do you know the reference points are wrong?"**
> We do not claim they are wrong. We looked at sub-metre captures and the full series for each point
> and wrote down what we see. Neither the reference labels nor our reading is expert-verified.

**"Did you tune on the validation points?"**
> No. Thresholds were fixed on the eight development points. The validation points were used once, for
> reporting.

**"The full queue has the same numbers as step one. What does the time series add?"**
> Order and dates. This check counts whether a point is flagged, not where it stands in the queue. The
> series puts 2.4 percent of the area first, with no false positive there, and gives every site a start
> date.

### Бенчмарки

Что нужно понимать. Мы сравнили шесть способов на одинаковых условиях: та же маска пикселей, та же
склейка в участки, то же правило сопоставления с 26 точками. Меняется только правило «пиксель
изменился». Скрипт `src/benchmark.py`, результат в `outputs/benchmark.csv`, страница «Бенчмарки».

Базовые методы:

- **Разность NDVI**: зелень упала больше порога. Классика, но не видит стройку на голой земле.
- **Величина вектора изменений**: насколько сильно изменились все шесть каналов. Реагирует и на
  яркость, поэтому срабатывает на всё подряд.
- **Спектральный угол**: насколько изменился «цвет» поверхности. Это половина нашего шага 1.

Порог каждого базового метода выставлен одним правилом по 8 точкам разработки: середина между самой
высокой точкой без изменений и самой низкой изменённой точкой выше неё. Получилось: падение NDVI ≥ 0,15,
величина ≥ 0,082, угол ≥ 6°.

**"What baselines did you compare against?"**
> Three classical two-date methods: NDVI differencing, change vector magnitude and spectral angle. Plus
> the organisers' own example baseline, quoted from the pitch training and not re-run by us.

**"Is the comparison fair?"**
> Every method runs on the same pixels, the same grouping into sites and the same matching rule. Only the
> pixel rule differs. Baseline thresholds come from the eight development points by one fixed recipe:
> the midpoint between the highest unchanged point and the lowest changed point above it.

**"Why do spectral angle and change magnitude flag half of the area?"**
> Because between two August images most farmland changes its spectrum: one field is harvested, another
> is green. They find all ten reference changes, but also four of ten unchanged points and 46 to 49
> percent of the area. Nobody can review that.

**"Why is your step one better than NDVI differencing?"**
> On this sample it flags less area, 19.5 against 21.2 percent, with one false positive instead of two.
> It also does not depend on vegetation being there before, because it asks for a change of spectrum
> and bare ground now.

**"The organisers' baseline has zero false positives. Yours has one."**
> Yes. Theirs misses three reference changes, ours misses one. On ten positives that is a trade of one
> false positive for two more detections. With this few points neither is clearly better, and we say so.

**"What is your precision and recall?"**
> On the sample, nine of ten flagged reference points are changes and nine of ten changes are flagged.
> We do not publish these as accuracy: with ten points per class the 95 percent interval for nine of
> ten runs from about 60 to 98 percent.

**"Is 26 points statistically meaningful?"**
> No, and the page says so. One point moves a rate by ten percentage points. It is a sanity check that
> the organisers defined, not an accuracy estimate.

**"What does the share of the area tell us?"**
> How much an inspector would have to look at. A method that flags half of the district finds
> everything and helps nobody. The confirmed tier is 2.4 percent of the area.

**"The full queue equals step one in this table. So the time series changes nothing?"**
> In this table, yes, because it counts whether a point is flagged, not where it stands in the queue.
> The series decides the order: 1,067 sites with no false positive on the sample go first, each with a
> start date. A ranking measure would need more reference points than we have.

**"Why did you not benchmark against a deep learning model?"**
> There is no labelled training set for this area, and a pretrained model would need its own validation,
> which 26 points cannot give. We compared against methods that can be run and checked in seconds.

**"How did you benchmark the AI components?"**
> We did not, and we say so. There is no ground truth for building footprints or for the site
> descriptions here. They are labelled as unverified and kept out of detection and ranking.

**"Can you re-run the benchmark now?"**
> Yes: `docker compose run --rm argus benchmark`. It takes a few seconds and stops with an error if its
> Argus row disagrees with the submitted metrics.

**"What would a proper validation look like?"**
> Expert labels or field visits for a stratified sample of a few hundred sites from both tiers, and then
> precision among the top-ranked sites. That is the second month of the pilot we propose.

**"How fast is it?"**
> Detection and the queue take about ten seconds on a four-core machine without a GPU. A point check
> takes four seconds. The whole pipeline takes about four minutes once the scenes are downloaded.

### 3D и ИИ

**"Is the 3D real?"**
> The ground and the outline are: a real archive photo and our detection. Buildings are outlined by
> Segment Anything, and heights are an AI estimate of storeys, not a measurement. It takes no part in
> detection or ranking.

**"How are building heights obtained?"**
> A vision-language model estimated the number of storeys from the photo, and we draw 3.2 metres per
> storey. It is labelled as an estimate everywhere.

**"Which AI model wrote the site descriptions?"**
> Claude, a vision-language model. It saw the before and after frames of the sixty highest-priority
> sites. The text is labelled as an AI reading and does not change rank or status.

**"Is the suggested next step generated by AI?"**
> No. It is a rule on how recent and how large the change is.

**"Can the AI be wrong?"**
> Yes, which is why it is labelled, kept out of the ranking, and the card says to verify on site.

### Данные и право

**"Can you tell legal from illegal construction?"**
> No, and we never say so. Imagery shows physical change. Whether work is approved is answered by the
> approval register, which the inspector checks. Every site is marked "requires review".

**"Do you use owner or personal data?"**
> No. Only imagery and open road data.

**"Is the sub-metre imagery yours?"**
> No. It is the Esri World Imagery archive, used for display only and not redistributed in the
> repository. In production the operator's own high-resolution imagery would take its place.

**"Do you use OpenStreetMap buildings?"**
> No. Only major roads, for one term of the priority score. A building missing from the map is never
> treated as evidence.

**"Why Sentinel-2 at ten metres and not higher resolution?"**
> It is free, covers the whole area every few days, and has five years of history. Ten metres is enough
> to find a site of a thousand square metres; sub-metre imagery is then used to look at it.

### Продукт и развитие

**"Who is the user?"**
> Construction and cadastral inspectors of Tashkent and the two districts of the pilot area.

**"What is new compared to existing tools?"**
> The history behind each site. Most change maps give a polygon. We give a ranked site with a start
> date, a written reason for its priority, and the reason why other changes are ranked lower.

**"What would you do next?"**
> Add Sentinel-1 radar to confirm building on bare land, review the top fifty sites together with city
> inspectors, and move to quarterly runs with a field mode that records the visit.

**"How does it scale to the whole country?"**
> The data is free and the processing is light: the full pipeline for 527 square kilometres takes about
> four minutes on four cores once the scenes are downloaded. It scales with area.

**"What was the hardest bug?"**
> In six scenes a radiometric offset was removed twice. Winter vegetation looked too high and start
> dates drifted to March 2025. We now decide from the data itself, not from a metadata flag.

---

## 12. Шпаргалка для живого показа

| Просят показать | Что нажать |
|---|---|
| «Покажите участок» | Очередь → строка 2 (CHG-0002, здания) |
| «Как менялось место» | «Таймлапс» → кнопка воспроизведения под картой |
| «Где доказательство» | График под картой; затем «Зелень: до и после» и подвигать шторку |
| «Что делает инспектор» | Карточка справа → «Запланировать выезд» → «Список выездов» |
| «Покажите 3D» | Вкладка «3D-досье» → CHG-0002 → «Проиграть» |
| «Покажите метрики» | Вкладка «Бенчмарки» |
| «Покажите точки проверки» | «Бенчмарки» → «Открыть 26 точек на карте» → VAL-08 |
| «Как это работает» | Вкладка «Как это работает» → «Как появляется контур участка» |
| «Запустите на другой точке» | Терминал: `docker compose run --rm argus inspect 41.2907 69.4843` |
| «Покажите пороги в коде» | `src/detect.py`, словарь `PRM` в начале файла |

Лучшие участки для показа: CHG-0002 (многоэтажки, 11 корпусов), CHG-0005, CHG-0007.
Участок CHG-0001 (465 га) в 3D не открывается: он больше сохранённого кадра.

---

## 13. Чего нельзя говорить

- **Слова «illegal» и «unpermitted» про участки.** Только «change», «site», «requires review».
- **«Точность 90%».** Только «9 из 10 на выборке организаторов».
- **«Нейросеть находит стройки».** Обнаружение идёт по правилам.
- **«Мы измеряем высоту зданий».** Это оценка.
- **«Мы определяем владельца или разрешение».** Таких данных у нас нет.
- **«Эталонные метки ошибочны».** Только «по нашему чтению снимков, не экспертному».
- **«Работает в реальном времени»** про подтверждение. Подтверждению нужен один сезон.

---

## 14. Словарь

| Термин | Значение |
|---|---|
| Sentinel-2 | Европейские спутники с открытыми снимками, 10 м на пиксель, пролёт раз в несколько дней |
| L2A | Уровень обработки: поправка на атмосферу уже сделана |
| NDVI | Индекс зелени от −1 до 1 |
| Spectral angle | Угол между спектрами двух дат; мера изменения «цвета» поверхности |
| SCL | Маска спутника: облако, тень, вода, снег |
| MMU | Минимальный размер участка, здесь 1 000 м² |
| Tier | Уровень очереди: 1 — подтверждённые, 2 — низкий приоритет |
| Onset | Дата начала, когда исчезла растительность |
| Seasonal peak | Сезонный пик зелени за год |
| Change point | Точка перелома в ряду |
| Segment Anything | Модель сегментации изображений от Meta; у нас только для зданий в 3D |
| EPSG:32642 | Проекция карты: UTM, зона 42 северная |
| Docker | Способ запустить всю платформу одной командой |

**Осторожно с сокращением SAM.** В дистанционном зондировании так называют спектральный угол
(Spectral Angle Mapper), а в машинном обучении — Segment Anything Model. Вслух говори полностью:
«spectral angle» и «Segment Anything».

---

## 15. Формат защиты

- **Этап 1:** ролик 3 минуты с ноутбука капитана, затем 2 минуты вопросов. Эксперты в это время
  смотрят GitHub, README и код. Проходной порог — 5 из 10 за рабочее решение.
- **Финал:** 5 минут с тем же роликом, затем 2 минуты вопросов с обязательным живым показом.
- **Критерии:** рабочее решение и демо 30%, данные и методы 20%, валидация 20%, воспроизводимость 15%,
  самостоятельный технический вклад 15%.
- **Жюри:** Константин Кан и Аброрбек Саидов («Узбеккосмос»), Карлис Скуя (HackTribe); ментор —
  Матисс Рейншмитс (asya.ai).
