"""기준 데이터 시드 (STEP 06-1 DetectionClass 초기 시드 · 판정 규칙 v1.0 · 사용 모델 · 장치).

확정 이물 = is_defect AND is_enabled AND conf ≥ 0.50 → 0~3, 5, 6
4번(rubber_glove_unused)은 is_enabled=FALSE → 0.25 이상 검출 시 UNKNOWN(판정보류)
"""
from django.db import migrations

CLASSES = [
    (0, "leaf_paper", "나뭇잎·종이류", True, True),
    (1, "plastic_stone_metal", "플라스틱류·돌·금속 등", True, True),
    (2, "branch", "나뭇가지류", True, True),
    (3, "insect", "벌레류", True, True),
    (4, "rubber_glove_unused", "고무장갑", True, False),
    (5, "disease_browning", "병해·갈변", True, True),
    (6, "green_onion_pepper", "파·고추", True, True),
]


def seed(apps, schema_editor):
    DetectionClass = apps.get_model("inspections", "DetectionClass")
    DecisionRule = apps.get_model("inspections", "DecisionRule")
    AIModel = apps.get_model("inspections", "AIModel")
    Device = apps.get_model("inspections", "Device")

    for class_id, name, label_ko, is_defect, is_enabled in CLASSES:
        DetectionClass.objects.update_or_create(
            class_id=class_id,
            defaults=dict(
                class_name=name, class_label_ko=label_ko, is_defect=is_defect, is_enabled=is_enabled
            ),
        )
    DecisionRule.objects.get_or_create(
        version="v1.0", defaults=dict(ng_threshold=0.50, review_threshold=0.25, is_active=True)
    )
    AIModel.objects.get_or_create(
        model_key="yolo11s_cabbage",
        version="exp050",
        defaults=dict(name="YOLO11s 배추 이물 exp050", is_active=True),
    )
    Device.objects.get_or_create(
        device_id="LINE1-CAM01",
        defaults=dict(name="1라인 카메라 1", line_name="LINE1", device_type="conveyor_sim"),
    )


def unseed(apps, schema_editor):
    apps.get_model("inspections", "Device").objects.filter(device_id="LINE1-CAM01").delete()
    apps.get_model("inspections", "AIModel").objects.filter(model_key="yolo11s_cabbage", version="exp050").delete()
    apps.get_model("inspections", "DecisionRule").objects.filter(version="v1.0").delete()
    apps.get_model("inspections", "DetectionClass").objects.filter(class_id__in=[c[0] for c in CLASSES]).delete()


class Migration(migrations.Migration):
    dependencies = [("inspections", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
