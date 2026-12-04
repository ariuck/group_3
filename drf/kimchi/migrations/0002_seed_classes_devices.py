"""STEP 08 초기 데이터: 검출 클래스 7행 + STEP 07 시나리오 장치 2대 + 모델 v1.0.

- 확정 이물 = is_defect AND is_enabled AND confidence >= 0.50 → Class 0~3, 5, 6
- 4 고무장갑: 학습 데이터 0장이라 is_enabled = FALSE (검출되면 UNKNOWN)
"""

from django.db import migrations

CLASSES = [
    # class_id, class_name, class_label_ko, is_defect, is_enabled
    (0, "leaf_paper", "나뭇잎·종이류", True, True),
    (1, "plastic_stone_metal", "플라스틱류·돌·금속류", True, True),
    (2, "branch", "나뭇가지류", True, True),
    (3, "insect", "벌레류", True, True),
    (4, "rubber_glove_unused", "고무장갑", True, False),
    (5, "disease_browning", "병해·갈변", True, True),
    (6, "green_onion_pepper", "파·고추", True, True),
]

DEVICES = [
    # device_id, name, line_name, device_type
    ("WEB-01", "웹 업로드", "WEB", "web_upload"),
    ("LINE2-CAM02", "2라인 카메라 2", "Line2", "conveyor_sim"),
]

MODELS = [
    # model_key, version, name
    ("yolo_cabbage", "v1.0", "배추 이물검출 YOLO v1.0"),
]


def seed(apps, schema_editor):
    DetectionClass = apps.get_model("kimchi", "DetectionClass")
    Device = apps.get_model("kimchi", "Device")
    AIModel = apps.get_model("kimchi", "AIModel")
    for class_id, name, label, is_defect, is_enabled in CLASSES:
        DetectionClass.objects.update_or_create(
            class_id=class_id,
            defaults=dict(class_name=name, class_label_ko=label, is_defect=is_defect, is_enabled=is_enabled),
        )
    for device_id, name, line_name, device_type in DEVICES:
        Device.objects.get_or_create(
            device_id=device_id, defaults=dict(name=name, line_name=line_name, device_type=device_type)
        )
    for model_key, version, name in MODELS:
        AIModel.objects.get_or_create(model_key=model_key, version=version, defaults=dict(name=name))


def unseed(apps, schema_editor):
    apps.get_model("kimchi", "DetectionClass").objects.filter(class_id__in=[c[0] for c in CLASSES]).delete()
    apps.get_model("kimchi", "Device").objects.filter(device_id__in=[d[0] for d in DEVICES]).delete()
    apps.get_model("kimchi", "AIModel").objects.filter(model_key__in=[m[0] for m in MODELS]).delete()


class Migration(migrations.Migration):
    dependencies = [("kimchi", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
