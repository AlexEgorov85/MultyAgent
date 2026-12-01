# Варианты озвучки скринкаста

Требования: русский язык, естественный голос, возможность получить отдельные
файлы на каждый сегмент (чтобы голос можно было заменить модульно).

## Быстрый выбор

| Сервис | Русские голоса | Бесплатно | Ключ | Качество |
|---|---|---|---|---|
| **Microsoft Edge TTS** (`edge-tts`) | Svetlana, Dmitry | да, без ключа | не нужен | хорошее, нейронное |
| **Azure AI Speech** | Svetlana, Dmitry, HD Masha/Lev | 0.5 млн символов/мес | нужен | очень хорошее, есть стили |
| **Yandex SpeechKit** | Alena, Filipp, Jane, Omazh, Zahar | пробный период | нужен | отличное для русского |
| **SaluteSpeech (Сбер)** | BysyncRun, Turbo | пробный период | нужен | отличное для русского |
| **ElevenLabs** | Multilingual v3 | 10 тыс. символов/мес | нужен для API | премиальное |
| **Google Cloud TTS** | ru-RU Wavenet/Neural2 | 1 млн символов/мес | нужен | хорошее |
| **Silero TTS** | aidar, baya, kseniya, xenia, eugene | локально, бесплатно | не нужен | хорошее, но нужен PyTorch |
| **Piper** | ruslan, denis, dmitri, irina | локально, бесплатно | не нужен | среднее/хорошее |

## OpenCode и OpenRouter

В каталоге моделей OpenCode есть только типы `chat`, `image` и `video` —
отдельной TTS/audio-модели нет. Через OpenRouter видны
`openai/gpt-audio` и `openai/gpt-audio-mini`, но запрос синтеза вернул
`403 Access denied by security policy`: провайдер блокирует аудио-вызов.

Для ролика выбран **freetts.ru — «Егор Тихонов»**: мужской молодой голос,
без ключа, скачивание MP3/WAV. Резерв — Edge TTS `Dmitry`/`Svetlana`.

## Что уже сгенерировано

В `reports/screencast/edge_samples/` лежат примеры Edge TTS:

- `01_intro_svetlana_15.mp3` — женский, +15 % темпа;
- `01_intro_svetlana_25.mp3` — женский, +25 %;
- `01_intro_dmitry_15.mp3` — мужской, +15 %;
- `02_analytics_svetlana_15.mp3` — женский, аналитический фрагмент.

Их можно слушать в панели файлов или в `voice_samples.html`.

## Ссылки

- Edge TTS: https://github.com/rany2/edge-tts
- Галерея голосов Azure: https://speech.microsoft.com/portal/voicegallery
- Azure TTS: https://learn.microsoft.com/azure/ai-services/speech-service/text-to-speech
- Yandex SpeechKit: https://cloud.yandex.com/ru/docs/speechkit/tts/
- SaluteSpeech: https://salute.sber.ru/
- ElevenLabs: https://elevenlabs.io/text-to-speech
- Google Cloud TTS: https://cloud.google.com/text-to-speech
- Silero: https://github.com/snakers4/silero-models
- Piper: https://github.com/rhasspy/piper

## Как подключить выбранный голос

Сейчас пайплайн принимает **один аудиофайл на сегмент**:

```
reports/screencast/audio/01_intro.wav
reports/screencast/audio/02_analytics.wav
...
```

Можно:

1. Сгенерировать голос в веб-интерфейсе сервиса и скачать WAV/MP3.
2. Положить файлы с именами сегментов в `reports/screencast/audio/`.
3. Собрать ролик:

   ```powershell
   .venv\Scripts\python.exe scripts\build_screencast.py
   ```

Если у сервиса есть API и ключ, генерацию можно автоматизировать — скажите,
какой сервис выбран, и я добавлю скрипт.
