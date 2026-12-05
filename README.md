# Виконав студент групи КП-61мп Вакульчук Ярослав

## Предметна область

Відеоспостереження за периметром з аналітикою подій (Відео, рух, освітленість)

## Призначення системи

Система призначена для цілодобового автоматизованого контролю периметра захищеного об'єкта за допомогою мережі IP-камер, сенсорів руху та рівня освітленості. Вона забезпечує виявлення порушників і класифікацію рухомих об'єктів локально на пристроях у режимі реального часу. У разі фіксації несанкціонованого проникнення миттєво сповіщає службу безпеки та адаптує параметри підсвічування до умов видимості. Центральний сервер веде захищений відеоархів подій та надає інструменти для швидкого розслідування інцидентів.

## Підсумковий архітектурний опис і діаграми

* [Архітектурний опис системи](docs/architecture.md)
* [Звіт з периферійного інференсу](docs/inference.md)
* [Контекстна діаграма](docs/diagrams/context.svg)
* [Компонентна діаграма](docs/diagrams/components.svg)
* [Діаграма розгортання](docs/diagrams/deployment.svg)

## Встановлення залежностей та завантаження моделі

```bash
python -m venv .venv
source .venv/Scripts/activate
pip install -r ai/requirements.txt -r smart/requirements.txt

mkdir -p ai/models
curl -L -o ai/models/ssd_mobilenet_v1_12.onnx \
  https://github.com/onnx/models/raw/main/validated/vision/object_detection_segmentation/ssd-mobilenetv1/model/ssd_mobilenet_v1_12.onnx
```

## Запуск складників

* Перевірка моделі ONNX та зведення розміщень (ЛР 4): `python ai/detect.py`, `python ai/bench.py edge float32`, `python ai/summary.py`
* Медіаконвеєр із виявленням людей та кодуванням (ЛР 2 + ЛР 4): `python pipeline/pipeline.py`
* Адаптивний відеопотік (ЛР 2): `bash stream/package.sh hls` та `python -m http.server 8000 --directory stream` (відкрити `http://localhost:8000/player.html`)
* Канал телеметрії MQTT (ЛР 3): `docker compose -f smart/docker-compose.yml up -d` та `docker compose -f smart/docker-compose.yml exec -T collector python stats.py`
