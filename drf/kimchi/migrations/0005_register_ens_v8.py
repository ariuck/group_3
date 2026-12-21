"""조합 검출기 ens_v8 을 AIModel 에 등록한다 (FastAPI AI_ENSEMBLE_CONFIG 로 켰을 때 결과에 기록할 모델).

등록이 없으면 검사 결과의 ai_model 이 NULL 로 남는다. 사용 버전(is_active)은 바꾸지 않는다 — 관리자 화면에서 전환한다.
"""
from django.db import migrations

KEY, VERSION = "yolo11s_cabbage", "ens_v8"


def register(apps, schema_editor):
    apps.get_model("kimchi", "AIModel").objects.get_or_create(
        model_key=KEY, version=VERSION, defaults=dict(name="배추 이물검출 YOLO11s 조합 ens_v8 (평균 모델 + 갈변 전담)", is_active=False),
    )


def unregister(apps, schema_editor):
    apps.get_model("kimchi", "AIModel").objects.filter(model_key=KEY, version=VERSION).delete()


class Migration(migrations.Migration):
    dependencies = [("kimchi", "0004_drop_duplicate_fk_indexes")]
    operations = [migrations.RunPython(register, unregister)]
