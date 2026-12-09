# Smart University Course Advisor — تقرير تدقيق الـML والتوصيات

**التاريخ:** 2026-12-09
**النطاق:** تدقيق بيانات وML وrecommendation logic للمشروع الحقيقي. البيانات synthetic، فالأرقام دي تثبت سلوك المشروع على البيانات دي فقط، ومش دليل أداء على طلاب حقيقيين.

## الملخص

**الحكم: ينفع يتعرض مع توضيح الإصلاحات والقيود.** التقييم الزمني سليم إجمالاً، والـHistGradientBoosting حقق R² = 0.414 على Fall-2026، مقابل -0.001 للـtraining-mean. كمان قلّل MAE حوالي **9.5%** مقارنة بمتوسط الطالب من تاريخه السابق. ده معناه إن النموذج فيه إشارة مفيدة زيادة عن المتوسط الشخصي، لكن التحسن متوسط، مش قفزة كبيرة.

اشتغلت على repo الفعلي زي ما طلبت، مش على نسخة منقولة. التغييرات اللي اتعملت مباشرة:

- وحّدت شرط تفضيلات المواعيد على توثيق المشروع: تجنّب بداية قبل 10:00 وتجنّب نهاية بعد 16:00، في recommender والـStreamlit labels والـnotebooks.
- خليت notebook التوصيات يستخدم category vocabulary المحفوظة في model bundle، عشان يطابق الـapp والموديل المحفوظ.
- نقلت المنطق القابل لإعادة الاستخدام إلى src/learning وsrc/search وsrc/optimization وsrc/evaluation؛ التطبيق والـnotebooks يستوردوا الموديولات دي.
- أضفت audit runners وpytest suite وملفات النتائج داخل audit/.
- نسخت المخرجات الأساسية للتقرير والعرض إلى results/، وتركت logs والـhashes والتفاصيل الكاملة داخل audit/results/.
- ما أعدتش تدريب أو حفظ الموديل، وما غيّرتش ملفات data/raw أو الـmodel. MD5 للـ12 CSV والموديل متطابق قبل/بعد، بالتفصيل تحت.

## 0 — جرد المشروع وطريقة العمل

| العنصر | المكان | اللي اتأكدنا منه |
|---|---|---|
| Notebook كامل | notebooks/course_advisor_ml.ipynb | EDA، تنظيف، features بتاريخ سابق، مقارنة موديلات، holdout، model bundle، recommendation وGPA. |
| Notebooks مقسمة | notebooks/01_data_exploration_preprocessing.ipynb، 02_model_training_evaluation.ipynb، 03_course_recommendations.ipynb | نفس تقسيم البيانات وfeatures الأساسية؛ notebook 03 يقرأ bundle المحفوظ. |
| التوصية في التطبيق | src/app/recommender.py وsrc/app/streamlit_app.py | eligibility، توقعات، ترتيب sections، جدول بلا تعارض، وGPA. |
| الداتا | data/raw/، data/schema.sql، docs/DATA_SCHEMA.md، data/README.md | 12 CSV صناعي؛ schema.sql يطابق headers، لكن DATA_SCHEMA.md ناقص عن الملفات الفعلية. |
| الموديل المحفوظ | models/course_advisor_model.joblib | اتحمّل وطلّع نفس توقعات notebook على 22 section مرشحة. ما اتكتبش فوقه. |
| اختبارات المكونات | tests/test_components.py | 7 اختبارات unittest سريعة للمكونات الأربعة؛ نجحت محلياً. |
| اختبارات audit | audit/tests/test_model.py | 9 اختبارات شاملة؛ pytest غير مثبت، لذلك لم تتنفذ كـpytest. |
| Learning core | src/learning/features.py، training.py، inference.py | ميزات point-in-time، تدريب/اختيار الموديل، وinference. |
| Search core | src/search/eligibility.py | أهلية المقررات حسب الفصل والنجاح والمتطلبات السابقة. |
| Optimization core | src/optimization/scheduler.py | ترتيب sections وفحص التعارض وبناء الجدول greedy. |
| Evaluation core | src/evaluation/metrics.py، baselines.py، gpa.py | مقاييس النماذج، baseline، وحساب GPA. |
| App integration | src/app/recommender.py | تحميل البيانات وتوصيل المكونات الأربعة. |

**المطلوب توقعه:** grade_points لكل تسجيل على مقياس 0–4. **الـfeatures المستخدمة:** 15 رقمية و5 categorical. term_credits مسموح حسب وصف الطلب لكنه مش داخل قائمة features الحالية. gpa_so_far مش مستخدم.

| Feature | المصدر | معروف وقت التسجيل؟ |
|---|---|---|
| admission_year | students | نعم، بيانات قبول الطالب. |
| high_school_score | students | نعم، بيانات قبول الطالب؛ قد تكون ناقصة وتتعامل معها الـpipeline. |
| study_hours_per_week | students | نعم، قيمة مُبلغ عنها؛ قد تكون ناقصة. |
| credit_hours, level, course_type, semester_offered, department, course_id | courses | نعم، بيانات الكتالوج/المقرر. |
| years_experience | instructors | نعم، بيانات المدرس. |
| attempt | grades، رقم المحاولة الحالية؛ وفي recommender يُحسب من المحاولات الأقدم + 1 | نعم، حالة retake معروفة قبل تسجيل المحاولة الحالية. |
| student_prior_mean/count/pass_rate | grades، سجلات الطالب في فصول أقدم فقط | نعم، بعد نهاية الفصول السابقة. |
| course_prior_mean/count | grades، درجات المقرر في فصول أقدم فقط | نعم، بعد نهاية الفصول السابقة. |
| instructor_prior_mean/count | grades، درجات المدرس في فصول أقدم فقط | نعم، بعد نهاية الفصول السابقة. |
| student_course_prior_count | grades، محاولات نفس الطالب والمقرر في فصول أقدم فقط | نعم، قبل التسجيل الحالي. |
| course_id, department, course_type, semester_offered, instructor_id | كتالوج courses وinstructors؛ categorical features | نعم حسب الكتالوج المُتاح. |

الـmodel families في notebook: Ridge، KNN، LinearSVR، NeuralNetwork/MLP، HistGradientBoosting، وXGBoost لو الحزمة متاحة. في البيئة الحالية XGBoost مش متاح، لذلك ما دخلش المقارنة المنفذة. اختيار الموديل من Spring-2026، والاختبار النهائي Fall-2026.

## 1 — فحوصات البيانات

قارنت headers لكل CSV بتعريف schema.sql: **12/12 مطابق**. تحميل الجداول في SQLite المؤقت نجح، وPRAGMA foreign_key_check رجّع **0 مخالفات**، وintegrity_check رجّع **ok**. التفاصيل في [schema_integrity.csv](results/schema_integrity.csv) و[data_quality.csv](results/data_quality.csv).

| الجدول | الصفوف | النواقص الملحوظة |
|---|---:|---|
| instructors | 20 | لا يوجد |
| courses | 52 | لا يوجد |
| prerequisites | 53 | لا يوجد |
| students | 1,400 | لا توجد خلايا ناقصة في CSV الفعلي |
| preferences | 1,400 | لا يوجد |
| sections | 70 | لا يوجد |
| grades | 27,269 | لا يوجد |
| course_activity | 27,269 | lms_logins: 1,114 وforum_posts: 1,114 |
| assessments | 218,152 | days_late: 115,714 |
| attendance | 668,542 | لا يوجد |
| feedback_instructor | 21,548 | comment: 5,415 |
| feedback_university | 2,597 | comment: 826 |

قيم grade_points كلها بين 0 و4. معدلات course_activity المفحوصة بين 0 و1، وكل ratings المفحوصة بين 1 و5، بدون مخالفات. باقي الأرقام في [missing_values.csv](results/missing_values.csv) و[range_checks.csv](results/range_checks.csv). ملاحظة: تقدير قديم في التقرير السابق قال إن students فيها نواقص؛ فحص CSV الفعلي أثبت إن عدد النواقص فيها صفر.

## 2 — Leakage وتقسيم البيانات

ترتيب semester_key صحيح: Fall-2023=4047، Spring-2024=4048، Fall-2024=4049، Spring-2025=4050، Fall-2025=4051، Spring-2026=4052، Fall-2026=4053. في بناء prior features، كل فصل يستخدم grades ذات semester_key أصغر strictly؛ لا يدخل نفس الفصل أو أي فصل لاحق. feedback المستخدم لترتيب المدرسين يُقصّ كذلك إلى فصول أقدم من target semester. score وgrade_points الحالي وgpa_so_far وبيانات نفس الفصل الكاملة مش ضمن features.

قوائم الـfeatures لا تحتوي الأعمدة الممنوعة المذكورة في طلب التدقيق، مثل final_exam_score أو attendance_rate الكاملة أو assessments أو feedback لنفس التسجيل. الـimputer/scaler/encoder المستخدمة في pipelines تتعلم من بيانات fit فقط؛ أما HistGradientBoosting فيستخدم categorical features مباشرة.

**استثناء عن قاعدة fit-on-train-only:** category vocabulary الحالية تُبنى من قوائم courses وinstructors كاملة، مش من train rows فقط (خلية 64 في الـnotebook الرئيسي). ده ما بيستخدمش grade labels، والكتالوج متاح وقت التسجيل، لكنه يخالف حرفياً شرط التدقيق الصارم للـvocab. تجربة vocab من train فقط غيّرت توقعات 22 section؛ أكبر فرق مطلق كان **0.09886165**، ولم تعد التوقعات مطابقة للموديل المحفوظ. التجربة موثقة في [vocabulary_parity_experiment.csv](results/vocabulary_parity_experiment.csv)، ولم أغيّر أو أستبدل الموديل المحفوظ.

| الجزء | القاعدة | الصفوف |
|---|---|---:|
| train | semester قبل Spring-2026 | 14,739 |
| validation لاختيار الموديل | Spring-2026 | 5,322 |
| تدريب تقييم Fall-2026 | كل الفصول قبل Fall-2026 | 20,061 |
| test النهائي | Fall-2026 | 7,208 |
| deployment refit | كل السجلات قبل Spring-2027، بعد تسجيل نتيجة Fall-2026 | 27,269 |

لا يوجد enrollment_id متداخل بين train/test أو final-training/test. وبعد تسجيل تقييم Fall-2026، الـnotebook يعيد fit للموديل للنشر على كل history قبل Spring-2027. تدقيق تشغيلنا اعترض joblib.dump لمنع الكتابة على الملف المحفوظ. الأعداد في [split_counts.csv](results/split_counts.csv) وترتيب الفصول في [term_order.csv](results/term_order.csv).

## 3 و4 — التحقق وإعادة التشغيل والنتائج

تثبيت requirements.txt بالنسخ المحددة تعطل بسبب DNS: الجهاز لم يستطع الوصول إلى pypi.org. لم أستنتج من ده إن الإصدارات غير موجودة. التنفيذ تم بالـPython المحلي C:\Miniconda3\python.exe (Python 3.14.6؛ numpy 2.5.2؛ pandas 3.0.5؛ scipy 1.18.0؛ scikit-learn 1.9.0؛ joblib 1.5.3؛ matplotlib 3.11.1). XGBoost وStreamlit وpytest غير متاحة. سجل المحاولة في [pinned_install.log](results/pinned_install.log).

بدلاً من kernel Jupyter، شغّل audit runner خلايا كود notebook الرئيسي بالتتابع في namespace نظيف، وسجّل المخرجات، ومنع joblib.dump. ده نفّذ منطق الـnotebook كله، لكنه **مش** تشغيل Restart and Run All في Jupyter وبنسخ requirements المطابقة؛ فإعادة الإنتاج الدقيقة بالـpinned environment ما زالت غير محسومة. لا توجد outputs محفوظة في notebooks نفسها.

الاختيار الفعلي كان HistGradientBoosting مع max_leaf_nodes=7 وl2_regularization=1.0، المختار على Spring-2026. المقاييس التالية على Fall-2026؛ within_0_5 هو نسبة التوقعات التي تبعد بحد أقصى 0.5 grade point:

| الطريقة | MAE | RMSE | R² | ضمن 0.5 |
|---|---:|---:|---:|---:|
| HistGradientBoosting | 0.5675 | 0.7154 | 0.4139 | 51.72% |
| Training mean قبل Fall-2026 | 0.7595 | 0.9351 | -0.0013 | 39.10% |
| Course prior mean قبل Fall-2026 | 0.7412 | 0.9159 | 0.0395 | 40.26% |
| Student past mean، point-in-time | 0.6269 | 0.7910 | 0.2836 | 48.49% |

الموديل أفضل من متوسط الطالب السابق بـMAE أقل 0.0595 (حوالي 9.5%). فده يرد على سؤال “هل هو مجرد average؟”: هو أحسن من المتوسط الشخصي، لكن التحسن محدود إلى متوسط. النتائج كاملة في [reproduced_metrics.csv](results/reproduced_metrics.csv)، ومقارنة المرشحين على validation في [validation_results.csv](results/validation_results.csv). XGBoost لم يُختبر بسبب غياب الحزمة.

الـablation على Fall-2026:

| الإعداد | MAE | التغير مقابل الكامل |
|---|---:|---:|
| كل الـfeatures | 0.5675 | — |
| بدون history | 0.6310 | +0.0636 |
| بدون instructor group | 0.5780 | +0.0106 |
| بدون categorical group | 0.5688 | +0.0013 |

الـshuffled-target control أعطى R² = **-0.0078**، قريب من الصفر، وده فحص سلبي معقول. permutation importance أعلى القيم: student_prior_mean (+0.1867 MAE عند تبديله)، high_school_score (+0.0392)، instructor_id (+0.0275)، course_id (+0.0143)، study_hours_per_week (+0.0066). بقية الجدول في [ablation_metrics.csv](results/ablation_metrics.csv) و[feature_importance.csv](results/feature_importance.csv).

MAE حسب مستوى الطالب: Level 1 = 0.650، Level 2 = 0.541، Level 3 = 0.529، Level 4 = 0.538. أعلى departments في العينة: ENG = 0.678 (392 صفاً)، PHYS = 0.622 (403)، PRJ = 0.625 (143). قليل التاريخ (prior count ≤2) = 0.653 مقابل 0.537 لمن لديهم تاريخ أكثر. retakes: 0.595 على 185 صفاً مقابل 0.567 على أول محاولة، 7,023 صفاً. كل القطاعات موجودة في [error_analysis.csv](results/error_analysis.csv).

أسوأ 10 أخطاء كلهم حالات الدرجة الفعلية فيها 0، وتوقعها الموديل بين 2.714 و3.435؛ ده معناه إن النموذج بيفوّت بعض حالات الرسوب الشديد. التفاصيل:

| Enrollment | Student | Course | Prior count | الفعلي | المتوقع | الخطأ المطلق |
|---|---|---|---:|---:|---:|---:|
| E022823 | ST1163 | STAT201 | 11 | 0.000 | 3.435 | 3.435 |
| E017947 | ST0917 | HUM101 | 0 | 0.000 | 2.995 | 2.995 |
| E012574 | ST0641 | ENG101 | 0 | 0.000 | 2.992 | 2.992 |
| E024283 | ST1246 | CS101 | 0 | 0.000 | 2.938 | 2.938 |
| E009186 | ST0461 | HUM101 | 0 | 0.000 | 2.922 | 2.922 |
| E006759 | ST0342 | CS203 | 11 | 0.000 | 2.816 | 2.816 |
| E006919 | ST0350 | MATH201 | 11 | 0.000 | 2.814 | 2.814 |
| E009241 | ST0463 | HUM301 | 21 | 0.000 | 2.782 | 2.782 |
| E015189 | ST0779 | HUM101 | 0 | 0.000 | 2.776 | 2.776 |
| E020532 | ST1044 | ENG101 | 0 | 0.000 | 2.714 | 2.714 |

والقائمة في [worst10_predictions.csv](results/worst10_predictions.csv).

## 5 — تدقيق recommendation logic

- الأهلية تستخدم sections للفصل المطلوب فقط، وتستبعد المواد التي سبق اجتيازها، وتتطلب اجتياز **كل** prerequisite. retakes تظل ممكنة للمواد غير المجتازة.
- فحص التعارض يشترط يوم مشترك وتقاطع حقيقي بين وقتي البداية والنهاية؛ فترات 1.5 و2 ساعة تتعامل معها نفس قاعدة overlap.
- الـscheduler greedy: يمنع التكرار والتعارض ويتبع max credits، لكنه لا يضمن min credits؛ في 50 طالباً عشوائياً حصلت 4 جداول أقل من الحد الأدنى، والتطبيق يعرض التنبيه. اختبار القيود لم يجد تعارضات أو مواد مكررة أو prerequisites ناقصة أو تجاوز max credits في العينة.
- بعد تصحيح cutoff إلى تعريف schema، تغيّر 13/50 من الجداول العشوائية. وعلى كل الطلاب الـ1,400 الذين لديهم مواد مرشحة، تغيّر **295 جدولاً (21.07%)** وبقي 1,105 كما هو. التفاصيل في [schedule_threshold_population_summary.csv](results/schedule_threshold_population_summary.csv) و[schedule_threshold_changes_all_students.csv](results/schedule_threshold_changes_all_students.csv).
- ترتيب المدرسين يستخدم متوسط تقييم الطالب السابق إن وجد، وإلا المتوسط العام السابق، وإلا fallback = 3.0. الترتيب فيه أوزان heuristic ثابتة: 0.75 للتوقع، 0.25 للتقييم المعدل، و0.25 bonus لليوم المفضل؛ لم أجد معايرة أو تبرير تجريبي لها.
- capacity معروض، لكنه غير مستخدم للاختيار. CSV فيه سعة نظرية فقط ولا يحتوي عدد المسجلين/المقاعد المتبقية، لذلك لا يمكن تقرير التوفر الفعلي.
- projected cumulative GPA يحسب أحدث محاولة لكل مقرر، موزونة بالساعات، ويستبدل قيمة المادة المجدولة (بما فيها retake) بتوقعها. إعادة حساب مستقلة للجداول غير الفارغة طابقت الصيغة. مقارنة gpa_so_far المخزن بهذه الصيغة لكل الطلاب أعطت أقصى فرق 0.005، ولا توجد فروق أكبر من 0.01.
- الفحوصات اليدوية نجحت للتكرارية، إعادة تحميل الموديل، حدود 0–4، طالب جديد بلا تاريخ (12 توقعاً)، قيم خلفية ناقصة، categories غير معروفة، والمدخلات المتطرفة. recommender يقبل قيماً مثل 999 و-100 ولا يتحقق من المجال بنفسه؛ التوقعات تُقصّ إلى 0–4 والـUI يقيّد المدخلات.

نتائج الاختبارات اليدوية في [recommendation_checks.csv](results/recommendation_checks.csv)، والمقارنة المباشرة مع الموديل المحفوظ في [saved_model_comparison.csv](results/saved_model_comparison.csv). استخدمت Streamlit shim بسيطاً لتعطيل cache decorator لأن Streamlit غير مثبت؛ ده مش اختبار واجهة Streamlit كاملة.

## 6 — الاختبارات وحدود التشغيل

أضفت tests/test_components.py وفيه 7 اختبارات unittest للمزايا الزمنية، eligibility، التعارض والحدود، metrics، وGPA؛ الأمر python -m unittest discover -s tests -v نجح. كمان audit/tests/test_model.py فيه 9 اختبارات شاملة تغطي forbidden columns، تقسيم IDs، metrics/ablations، shuffled target، recommendation reload، طالب جديد وحماية hashes، robustness، 50 جدولاً، وmanual templates. pytest حاول التشغيل لكن البيئة رجّعت: C:\Miniconda3\python.exe: No module named pytest. سجل المحاولة في [pytest_attempt.log](results/pytest_attempt.log). لذلك ما أقولش إن pytest suite نجح؛ اللي نجح هو audit runners اليدوية وملفات نتائجها.

## 7 — توثيق وادعاءات المشروع

- notebooks الأربعة فيها fallback لمسار Windows ثابت C:UsersodaySmart-University-Course-Advisor؛ لو اكتشاف repo تلقائياً فشل، المسار ده مش هيطابق الجهاز الحالي.
- خلايا notebooks بلا outputs محفوظة. ده يجعل عرض النتائج يتطلب تشغيلها من جديد.
- requirements.txt لا يضم pytest أو Jupyter رغم وجود suite وتشغيل notebook ضمن خطوات README. تثبيت الحزم المحددة لم يمكن التحقق منه بسبب DNS.
- README.md اتحدّث ليعرض إن Search بيحدد الأهلية وإن Optimization بيستخدم greedy schedule، وإن notebooks واجهات تعليمية فوق الموديولات المشتركة.
- data/README.md:57 يقول إن متوسط تقييم المدرس من فصول أقدم feature لنموذج Learning. الكود الحالي لا يستخدم feedback كـgrade feature؛ يستخدمه لترتيب instructors فقط.
- README.md:53 يسرد README.ar.md، والملف غير موجود.
- docs/DATA_SCHEMA.md يوصف كـactual schema لكنه غير مكتمل: لا يوثق years_experience، وأوزان تقييم المقرر، وحقول grades مثل enrollment_id/instructor_id/term_credits/fail_reason، ولا جداول course_activity وassessments وattendance وfeedback.
- manual_training CSVs موجودة كقوالب headers فقط؛ دمجها في notebook يتم في الذاكرة، ولم نختبر workflow ببيانات فعلية.

## 8 — سجل النتائج والتغييرات المقترحة

| ID | Severity | المشكلة والدليل | المكان | المقترح / الحالة |
|---|---|---|---|---|
| APPLIED-1 | Medium | cutoff القديم 09:00/18:00 خالف تعريف schema 10:00/16:00؛ المقارنة السكانية غيّرت 295/1,400 جدولاً. | recommender.py:196–199؛ notebooks الرئيسي و03؛ streamlit_app.py:73–74 | **اتطبق:** أصبحت القواعد start ≥10:00 وend ≤16:00، مع تحديث labels. |
| APPLIED-2 | Low | notebook 03 كان يحتاج vocabulary متطابقة مع bundle وقت inference. | notebooks/03_course_recommendations.ipynb:509 | **اتطبق:** قراءة category_vocab من الموديل المحفوظ؛ مقارنة 22 صفاً تطابق فيها prediction تماماً. |
| FIX-1 | Medium | category vocabulary مبنية على كامل الكتالوج لا train فقط؛ تجربة train-only غيرت التوقعات حتى 0.09886 على 22 صفاً. | notebook الرئيسي خلية 64؛ bundle المحفوظ | قرروا هل الأولوية للالتزام الصارم بـtrain-only. لو نعم، يلزم إصدار/إعادة تدريب bundle ومقارنة parity، ولا يُستبدل الموديل الحالي بدون قرار إصدار. |
| FIX-2 | Medium | مسار fallback ثابت باسم مستخدم/جهاز مختلف. | notebooks الأربعة، خلايا بداية تحميل الملفات | استبداله برسالة واضحة عند فشل repo autodiscovery بدل مسار جهاز بعينه. |
| FIX-3 | Low | توثيق feedback كـfeature لا يطابق استخدامه الفعلي كـranking فقط. | data/README.md:57 | تعديل الجملة لتقول إنه يساهم في ترتيب المدرسين؛ لا يتنبأ بالدرجة. |
| APPLIED-3 | Low | وصف هيكل الـrepo وطريقة الجدولة في README لم يكن يعكس التنفيذ. | README.md:19–55؛ src/README.md؛ component READMEs | اتطبق: README يعرض مكان كل مكون، ويصف الجدول بأنه greedy ولا يدّعي أنه أفضل حل عالمي. |
| FIX-5 | Medium | pytest/Jupyter غير مثبتين ضمن requirements؛ pytest غير موجود حالياً، والتثبيت الكامل تعطل بسبب الشبكة. | requirements.txt وREADME.md:74–80 | أضيفوا tooling في dev requirements بعد التحقق من نسخ متاحة، ثم شغّلوا pytest وnotebook في بيئة قابلة لإعادة الإنتاج. |
| FIX-6 | Low | DATA_SCHEMA.md ناقص مقارنة بالـCSV وschema.sql الفعليين. | docs/DATA_SCHEMA.md:8–73 | استكمال الأعمدة والجداول الناقصة أو توليده من schema.sql. |
| FIX-7 | Medium | greedy scheduler قد يرجع أقل من min_credit_hours؛ 4/50 في العينة بعد تطبيق الوقت الموثق. | recommender.py:200–210، وstreamlit_app.py | قرروا هل التنبيه الحالي كافٍ أم يلزم backtracking/تحسين الجدول لتحقيق الحد الأدنى. |
| FIX-8 | Medium | أوزان ranking ثابتة بلا تقييم؛ capacity غير مفروضة لغياب عدد المقاعد المشغولة. | recommender.py:189–205؛ sections.csv | وثّقوا الأوزان أو قيّموها. لا تفرضوا capacity قبل توفير availability/enrollment counts. |
| FIX-9 | Low | notebooks بلا outputs محفوظة؛ README يذكر README.ar.md غير الموجود. | notebooks الأربعة؛ README.md:53 | احفظوا نتائج تشغيل موثوق، وحدّثوا فهرس الملفات. |

### تغييرات صغيرة مقترحة (لم تُطبق)

- data/README.md: استبدال وصف أن instructor rating feature بوصف أنه ranking signal فقط.
- notebooks: حذف fallback لمسار C:UsersodaySmart-University-Course-Advisor واستبداله بخطأ يشرح أن repo root لم يُكتشف.
- categories: لا أقدم تعديل سطر واحد لأنه يحتاج تغيير ترتيب بناء split/vocab ثم إصدار bundle جديد؛ تعديل vocab وحده يكسر parity الحالي.
- scheduler: الاختيار بين تحذير min-credit الحالي وalgorithm يضمن الحد الأدنى قرار سلوك منتج، وكذلك تعريف مصدر المقاعد الفعلية.

### يحتاج قرار

1. هل تريدون تطبيق شرط train-only على category vocabulary مع bundle جديد ومقارنة جديدة؟
2. هل التنبيه عند عدم الوصول إلى minimum credits كافٍ؟
3. هل الأوزان الحالية مجرد heuristic مقبول أم تريدون معايرتها على معيار واضح؟
4. هل يتوفر مصدر عدد الطلاب/المقاعد المتبقية لتفعيل capacity؟
5. هل المطلوب في التسليم يكتفي بتنفيذ eligibility وgreedy scheduling الحاليين، أم مطلوب search/optimization أوسع؟

### غير مفحوص بالكامل

- Restart and Run All في Jupyter باستخدام نسخ requirements الدقيقة؛ الشبكة لم تسمح بالتثبيت، وJupyter لم يكتمل تشغيله.
- XGBoost model family، والـStreamlit UI end-to-end.
- أثر بيانات manual_training بعد إضافة تسجيلات حقيقية (القوالب الحالية فارغة).
- أي تعميم على بيانات جامعية حقيقية؛ البيانات synthetic.
- فاعلية ranking weights أو السعة التشغيلية؛ لا يوجد ground truth أو عدد مقاعد مشغولة.
- إعادة تدريب bundle بإعداد vocab train-only؛ لم أستبدل الموديل المحفوظ.

## أوامر إعادة الفحوصات

استخدموا نفس بيئة Python التي فيها numpy/pandas/scikit-learn؛ التثبيت المطابق للـpins يحتاج شبكة تعمل. من مجلد جذر المشروع:

<pre>
python -m unittest discover -s tests -v
python audit/run_notebook_audit.py
python audit/run_recommender_checks.py
python audit/compare_all_schedule_rules.py
python -m pytest -q audit/tests/test_model.py
python audit/hash_snapshot.py before
python audit/hash_snapshot.py after
</pre>

سطر pytest حالياً يفشل إذا pytest غير مثبت. ولقياس MD5 قبل/بعد أي تشغيل، خذوا before قبل التنفيذ ثم after بعده وقارنوا الملفين.

## MD5: data/raw والموديل لم يتغيروا

العمودان في [md5_before.csv](results/md5_before.csv) و[md5_after.csv](results/md5_after.csv) متطابقان لكل الملفات الـ13:

| الملف | MD5 قبل وبعد |
|---|---|
| data/raw/assessments.csv | b2ca256fbb1b88759a06d6907c5875a4 |
| data/raw/attendance.csv | f07471c68bfe97ad3b3abb365cd6f9f3 |
| data/raw/course_activity.csv | bd5fea7baf50d69e199a1b09f6f1e1ab |
| data/raw/courses.csv | 64a3db36a075a647aa6084dded5d394f |
| data/raw/feedback_instructor.csv | 619e0603b738874e9d64346fd99e6159 |
| data/raw/feedback_university.csv | f9a02930bd2f8b108e4b0e0ec95db960 |
| data/raw/grades.csv | 1b384e7243fcff06bbecef152260f9e8 |
| data/raw/instructors.csv | a545eb26864f47d15521728c5d7c5474 |
| data/raw/preferences.csv | a8262a006417001884a24e85e01a6875 |
| data/raw/prerequisites.csv | 2b87ac2e2cabc0d2f0ef9ac7afb58ee8 |
| data/raw/sections.csv | 9b7c437d09a9614c755645715abf1811 |
| data/raw/students.csv | e4535b0c84c544103221e7a1a979977b |
| models/course_advisor_model.joblib | 15a1989d73eb5ce27b6d6df7e79ed204 |

## قائمة مراجعة قبل المناقشة

- [ ] تأكيد cutoff المواعيد الجديد وتأثيره على 295 طالباً.
- [ ] حسم هل هنلتزم بـtrain-only vocabulary ونصدر bundle جديداً.
- [ ] توفير بيئة تثبيت/تشغيل فيها pins وJupyter وpytest وXGBoost، أو تحديث tooling بعد تحقق الفريق.
- [ ] حسم سياسة minimum credits وranking weights وبيانات capacity.
- [ ] تحديث README وDATA_SCHEMA.md عشان يطابقوا الكود الفعلي.
- [ ] ذكر أن البيانات synthetic وأن MAE ما زال 0.5675، خصوصاً أن أسوأ 10 أخطاء كانت درجات فعلية صفر.
