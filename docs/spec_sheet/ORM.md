# ORM

ORM(Object-Relational Mapping)은 파이썬 클래스와 객체를 DB 테이블과 행에 대응시켜, SQL을 직접 쓰지 않고 파이썬 코드로 조회·저장·수정하게 해 주는 방식입니다. 우리 프로젝트는 drf/kimchi/models.py의 모델 11개가 테이블 11개이고, 같은 코드로 운영 DB인 PostgreSQL과 테스트용 SQLite를 모두 다룹니다.

| 개념 | 우리 코드 | DB에서 실제로 일어나는 일 | 설명 |
|---|---|---|---|
| 모델 클래스 = 테이블 | class InspectionJob(models.Model) (models.py) | CREATE TABLE inspections_inspectionjob (...) | 클래스 하나가 테이블 하나입니다. 모델 11개 = 테이블 11개. |
| 필드 = 컬럼 | class_id = models.SmallIntegerField(primary_key=True), durations_ms = models.JSONField(...) | class_id SMALLINT PRIMARY KEY, durations_ms JSON (SQLite는 TEXT로 저장, PostgreSQL은 jsonb) | 필드 종류가 컬럼 타입과 제약(PK, NULL 허용, UNIQUE)으로 바뀝니다. |
| Meta.db_table | User: db_table = "accounts_user", Device: db_table = "inspections_device" | 기본 이름(앱이름_모델이름) 대신 지정한 이름으로 테이블 생성 | 테이블명세서의 accounts_*, inspections_* 이름과 코드를 일치시키려고 고정했습니다. |
| ForeignKey = 외래키 | UserLine.user = ForeignKey(User), UserLine.device = ForeignKey(Device) | user_id, device_id 컬럼 + FOREIGN KEY 제약 | 작업자와 담당 라인을 연결합니다. 권한 검사(accessible_device_ids)가 이 테이블을 읽습니다. |
| OneToOneField | InferenceEvent.job = OneToOneField(InspectionJob) | job_id 컬럼에 UNIQUE + FOREIGN KEY | 검사 작업(Job) 1건당 결과(Event)는 최대 1개입니다. |
| on_delete | DetectionResult.inference_event: on_delete=models.DB_CASCADE / detection_class: on_delete=models.DO_NOTHING | DB의 ON DELETE CASCADE로 결과를 지우면 검출 박스도 같이 삭제 | 고아 데이터를 막습니다. 클래스는 지우지 않고 is_enabled로 끕니다. |
| CheckConstraint | ck_det_bbox: Q(bbox_x1__gte=0, ..., bbox_y2__lte=1) & Q(bbox_x1__lte=F("bbox_x2"), bbox_y1__lte=F("bbox_y2")) | CHECK (bbox_x1 >= 0 AND ... AND bbox_x1 <= bbox_x2 AND bbox_y1 <= bbox_y2) | 좌표가 0~1 범위이고 x1≤x2, y1≤y2인 박스만 저장됩니다. 자동테스트에서 잘못된 박스가 이 제약에 막히는 것을 확인했습니다. |
| makemigrations / migrate | drf/kimchi/migrations/0001_initial.py, 0002_seed_v1_1.py, 0003_spec_columns_defaults_on_delete.py | 변경 내역만큼 CREATE TABLE / ALTER TABLE 실행 | 모델 변경 이력이 파일로 남아 팀원 DB와 PostgreSQL에 같은 순서로 적용됩니다. |
| objects.filter (조회) | InferenceEvent.objects.filter(decision=InferenceEvent.Decision.UNKNOWN, final_decision__isnull=True) (api_views.py ReviewListView) | SELECT ... FROM inspections_inferenceevent WHERE decision = 'UNKNOWN' AND final_decision IS NULL | 판정보류 중 아직 확정되지 않은 결과를 가져옵니다. |
| select_related / prefetch_related | InferenceEvent.objects.select_related("job__device", "ai_model", "decision_rule").prefetch_related("detections__detection_class") | JOIN 한 번으로 연관 테이블을 같이 읽고, 검출 박스는 쿼리 1번으로 묶어 읽음 | 목록을 그릴 때 행마다 쿼리가 나가는 N+1 문제를 줄입니다. |
| objects.create / bulk_create (저장) | InferenceEvent.objects.create(...), DetectionResult.objects.bulk_create(det_objs) (services.py) | INSERT 한 번, 검출 박스는 INSERT 한 번에 여러 행 | 이물이 여러 개여도 박스를 한 번에 저장합니다. |
| transaction.atomic | @transaction.atomic def _save_inspection_result(...) (services.py) | BEGIN → 모두 성공하면 COMMIT, 오류면 ROLLBACK | Event·DetectionResult 저장과 Job SUCCESS 처리가 함께 되거나 함께 취소됩니다. 롤백되면 Job은 FAILED로 남깁니다. |

| ORM을 쓰는 이유 | DB 교체: SQLite에서 PostgreSQL로 바꿀 때 settings.py의 DATABASES(POSTGRES_DB 환경변수)만 바꾸고 모델·조회 코드는 그대로 씁니다. |
|---|---|
|  | 보안: 값이 항상 파라미터로 전달돼 SQL 인젝션을 막습니다. |
|  | 이력 관리: 마이그레이션 파일로 테이블 변경을 Git에서 팀원과 공유합니다. |
| ORM의 한계 | 만들어지는 SQL이 코드에 안 보여서, select_related를 빠뜨리면 N+1 쿼리가 생깁니다. 쿼리 수를 따로 점검해야 합니다. |
|  | 복잡한 대량 집계는 ORM보다 SQL이 나을 수 있습니다. 우리는 대시보드 집계를 lakehouse.py에서 Mart로 미리 만들어 두는 방식으로 해결했습니다. |
