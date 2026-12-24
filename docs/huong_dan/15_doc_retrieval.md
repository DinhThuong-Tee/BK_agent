# 15. Đọc từng đoạn: `retrieval.py` (BM25 và luật xếp hạng)

[Về mục lục](00_muc_luc.md) · Mã nguồn:
[retrieval.py](../../app/skill_runtime/student_qa/regulations/retrieval.py)

Số dòng theo commit `e82b2ab`. File này **không gọi model nào**. Phần vector và gộp RRF nằm ở
`hybrid_retrieval.py` cạnh nó.

## 0. Bản đồ

```
regex và hằng số           luật nhận diện khóa, học kỳ, sau đại học…
hàm phạm vi áp dụng        đoạn này dành cho ai?
QUERY_ALIASES              cách nói của sinh viên -> cách viết của quy chế
Passage, RetrievedPassage  dữ liệu
LinearGraphRetriever
   __getattr__ / ensure_built / _build       dựng chỉ mục khi cần
   restore_diacritics                        khôi phục dấu
   _split_markdown / _load                   đọc tệp
   search                                    chấm điểm
```

Nhiều hằng số có chú thích ghi **câu hỏi thật nào bị sai** và ngày đo. Đó là tài liệu quý: đừng xóa một luật khi chưa
chạy lại bộ câu hỏi trong `evals/regulations/`.

## 1. Biểu thức chính quy (dòng 14–45)

| Tên | Bắt cái gì | Điểm đáng chú ý |
|---|---|---|
| `TOKEN` | từ dài ≥ 2 ký tự, gồm chữ Việt | **chữ số đơn bị bỏ**, nên "1 môn" không làm khóa được |
| `HEADING` | tiêu đề Markdown | `re.MULTILINE` để `^` khớp đầu mỗi dòng |
| `COHORT` | "k68" | loại "phòng k12" bằng nhìn ngược `(?<!…)` |
| `SEMESTER` | "2026.2", "20262" | loại chuỗi phiên bản "2023.1.0" |
| `ENTITY` | 1–4 từ viết hoa liền nhau | dùng làm "thực thể" cho điểm láng giềng |
| `OLD_COHORT`, `SCOPE_COHORTS`, `ENGINEER_ONLY` | dòng `> Văn bản:`, `> Áp dụng:` ở đầu đoạn | đọc metadata do đường ống ghi |

Các hệ số: sau đại học ×0,5; nguồn ngoài ×0,8; từ để hỏi ×0,5.

## 2. Phạm vi áp dụng (dòng 48–114)

- `covered_cohorts`: trả tập `{"k65","k66","k67"}`. Phần trong ngoặc bị bỏ vì nói về văn bản khác.
- `scope_cohort_ranges`: trả các khoảng `(thấp, cao)`; "trở đi" là tới 99, "trở về trước" là từ 0.
- `own_cohort`: khóa đặt trong Cá nhân hóa, **chỉ dùng khi câu hỏi không nêu khóa**. Câu hỏi luôn ưu tiên hơn hồ sơ.
- `cohort_factor`: đoạn chỉ dành cho khóa khác thì ×0,6; còn lại ×1,0.
- `misses_old_cohort`: phụ lục khóa cũ mà không ai hỏi tới khóa đó.

Chú thích dòng 60–64 kể lại thử nghiệm thất bại (thưởng đúng khóa làm tụt từ 57/69 còn 44/69).

## 3. `QUERY_ALIASES` (dòng 116–223)

Khóa là 1–3 từ liên tiếp, giá trị là chữ quy chế hay dùng.

```python
("rớt",): "không đạt điểm F cảnh báo học tập và buộc thôi học"
```

`("rớt",)` có dấu phẩy vì đó là tuple một phần tử.

Đây là **mở rộng truy vấn**: sinh viên nói "rớt", quy chế không có chữ đó. Từ thêm vào chỉ nặng 0,5 để không lấn át lời
gốc. Chú thích cũng ghi những alias **không** thêm (như "cpa") vì làm mất kết quả đúng.

Điểm yếu cần thấy: cách này phải bảo trì tay. Phần vector bù cho những cách nói chưa liệt kê.

## 4. Hàm phụ (dòng 238–287)

- `grade_numbers`: lấy số thập phân có thể là điểm; loại ngày ("ngày 15.8") và giờ ("7.30h").
- `_unaccented`: bỏ dấu mà chuỗi không đổi thì người dùng gõ không dấu.
- `names_engineer`, `names_postgrad`: câu hỏi hoặc hồ sơ có nhắc bậc học đó không. `norm = fold if … else str` chọn hàm
  chuẩn hóa rồi dùng như nhau cho cả hai bên so sánh.

## 5. Kiểu dữ liệu (dòng 290–304)

```python
@dataclass(frozen=True, slots=True)
class Passage:
```

`dataclass` tự viết hàm khởi tạo. `frozen` cấm sửa sau khi tạo (an toàn khi nhiều luồng cùng đọc). `slots` tiết kiệm bộ
nhớ. `Counter` là dict đếm số lần xuất hiện.

## 6. Dựng chỉ mục khi cần (dòng 317–393)

### 6.1. `__getattr__` và `ensure_built`

`__getattr__` chỉ chạy khi thuộc tính **chưa có**. Truy cập `retriever.passages` trước khi dựng sẽ kích hoạt dựng.

```python
if "_built" in self.__dict__: return
with self._build_lock:
    if "_built" in self.__dict__: return     # kiểm lần hai
    index = object.__new__(type(self))       # object tạm
    index._build(self._input_dir)
    self.__dict__.update(index.__dict__, _built=True)
```

Đây là **khóa kiểm tra hai lần**. Lần hai cần vì luồng khác có thể đã dựng xong trong lúc mình chờ khóa. Dựng trên object
tạm rồi chép một lượt để không luồng nào thấy chỉ mục dở. Lý do: khởi động app nhanh hơn (chương 07).

### 6.2. `_build`

| Dòng | Tạo ra | Dùng để |
|---|---|---|
| 343 | `passages` | mọi đoạn |
| 344, 351–354 | `document_frequency` | số đoạn chứa mỗi từ (cho IDF) |
| 355–359 | `entity_to_passages` | chỉ mục ngược thực thể → đoạn |
| 360–361 | `average_length` | chuẩn hóa độ dài |
| 362–369 | học kỳ, phạm vi, khoảng số | áp luật lúc tìm, khỏi tính lại |
| 372–380 | `folded_terms`, `folded_frequency` | không gian từ **không dấu** |
| 381–382 | `headings` | thưởng trùng tiêu đề; thêm dấu cách hai đầu để so nguyên từ |
| 385–393 | `unigrams`, `bigrams`, `accented_forms` | khôi phục dấu |

Chi tiết đáng học (347–354): phụ lục khóa cũ **tìm được nhưng không tính vào thống kê**. 67 bảng K65 lặp "học phần",
"tín chỉ" làm đổi IDF, khiến năm câu hỏi không liên quan mất đáp án. Thêm dữ liệu có thể làm **câu khác** tệ đi.

## 7. `public_names` và `restore_diacritics` (dòng 399–442)

`public_names`: tên người có sẵn trong văn bản trường (Trần Đại Nghĩa) được bộ che thông tin giữ lại.

`restore_diacritics`: "bao luu" → "bảo lưu". Cách làm là thuật toán **Viterbi**:

1. mỗi từ không dấu có vài ứng viên có dấu (`accented_forms`);
2. chọn **chuỗi** ứng viên hợp lý nhất, dựa vào số lần hai từ đi cạnh nhau trong kho (`bigrams`);
3. `best` giữ cho mỗi ứng viên hiện tại con đường điểm cao nhất dẫn tới nó, nên không phải thử mọi tổ hợp.

Điểm dùng `math.log` để cộng thay vì nhân; `+ 0.1` để cặp chưa thấy không thành log(0).

`_bare`: trong câu có dấu một phần, chỉ thêm dấu cho từ mà kho viết **có dấu nhiều hơn 8 lần**. "thi", "bao" giữ nguyên.

Đoạn cuối (430–434) ghép lại đúng dấu câu và khoảng trắng của câu gốc.

## 8. Đọc và cắt tệp (dòng 444–471)

- cắt theo tiêu đề;
- tiêu đề đứng một mình được **gộp xuống đoạn sau** (455–460);
- đoạn dưới 40 ký tự bị bỏ;
- `id` là `tên_tệp:thứ_tự:0`.

## 9. `search`: chấm điểm (dòng 473–562)

### 9.1. Chuẩn bị truy vấn (476–502)

Câu không dấu thì toàn bộ so sánh chuyển sang không gian bỏ dấu. Câu có dấu đi đường cũ, không bị ảnh hưởng.

```python
words = ... [:MAX_QUERY_WORDS]                       # chỉ 200 từ đầu
query = Counter(words)                               # từ -> trọng số
phrases = set(zip(words, words[1:]))                 # các cặp từ liền nhau
runs = {tuple(words[i:i+n]) for n in (1,2,3) ...}    # cụm 1-3 từ để dò alias
```

`zip(words, words[1:])` là mẹo lấy các cặp liền kề.

Rồi thêm alias (×0,5), giảm trọng số từ để hỏi, ghi lại khóa và học kỳ được nêu.

### 9.2. BM25 (503–512)

```python
idf = log(1 + (N - df + 0.5) / (df + 0.5))
điểm += trọng_số * idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * L / L_tb))
```

Ví dụ với số giả định, N = 2.000 đoạn, đoạn dài đúng bằng trung bình, từ xuất hiện 2 lần:

| Từ | Số đoạn chứa (df) | idf | phần tần suất | điểm |
|---|---|---|---|---|
| hiếm | 20 | ≈ 4,58 | 2×2,5/3,5 ≈ 1,43 | ≈ 6,5 |
| phổ biến | 1.000 | ≈ 0,69 | 1,43 | ≈ 1,0 |

Một từ hiếm đáng giá hơn sáu lần từ phổ biến.

### 9.3. Thưởng trùng tiêu đề (513–520)

Mỗi cặp từ của câu hỏi nằm trong tiêu đề được cộng 1,5 lần tổng idf. Đoạn **không** nhắc khóa hay học kỳ được hỏi chỉ
được 0,75.

### 9.4. Khoảng số (521–528)

"CPA 3,195" khớp đoạn có khoảng chứa nó: cộng nửa điểm cao nhất. Chỉ cho đoạn **đã có điểm** từ từ ngữ. `high + 0.01`
để số nằm giữa "2,5–3,19" và "3,2–3,59" vẫn tìm được bảng.

### 9.5. Các luật phạm vi (529–547)

Lần lượt: sau đại học, nguồn ngoài, kỹ sư chuyên sâu, khóa của sinh viên, và **xóa** phụ lục khóa cũ. Ghi chú 545: chỉ
hạ điểm thì bảng K65 vẫn chiếm chỗ nên phải xóa hẳn.

`list(...)` ở dòng 546 cần thiết: không được xóa khóa của dict đang duyệt.

### 9.6. Một bước đồ thị thực thể (548–560)

```
lấy vài đoạn điểm cao nhất làm "hạt giống"
với mỗi thực thể trong hạt giống:
    mỗi đoạn khác cũng nhắc thực thể đó được thưởng
    thưởng = điểm hạt giống × 0,12 / (số đoạn chung thực thể − 1)
```

Ba cái hãm:

- thực thể phổ biến chia phần thưởng cho nhiều đoạn nên gần như bằng 0;
- mỗi đoạn chỉ lấy **mức lớn nhất**, không cộng dồn (`max`);
- chỉ lan **một bước**, tính từ điểm từ vựng gốc (`lexical`), không lặp.

Đây là chỗ tên lớp `LinearGraphRetriever` bắt nguồn: tìm kiếm tuyến tính cộng một bước đồ thị, không cần LLM.

### 9.7. Trả kết quả (561–562)

Sắp giảm dần, lấy `limit`, bỏ điểm ≤ 0.

## 10. Thử tự làm

Chạy được mà không tốn phí:

```python
from pathlib import Path
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever

r = LinearGraphRetriever(Path("input"))
for item in r.search("điều kiện xét tốt nghiệp", 5):
    print(item.score, item.passage.source, item.passage.section)
print(r.restore_diacritics("thu tuc bao luu"))
```

Sau đó thử: đổi một hệ số, chạy `scripts/benchmark_retrieval.py`, so kết quả trước và sau, rồi hoàn lại.

## 11. Nhận xét khi đọc

| Hay | Cần lưu ý |
|---|---|
| Không phụ thuộc mạng, giải thích được điểm số | Nhiều hằng số chỉnh tay theo bộ câu hỏi, dễ quá khớp |
| Mỗi luật có lý do ghi kèm | `QUERY_ALIASES` dài dần, khó biết mục nào còn cần |
| Câu có dấu và không dấu tách đường | `search` dài, gộp nhiều luật; tách từng luật thành hàm sẽ dễ test hơn |

Cột bên phải là ý kiến của người viết tài liệu, chưa được đo.
