"""How students word things, for the models that read their questions (intent model and answer model).

Only the meaning of words, never a rule: the rules come from the cited sources. Found in the evaluation of 300 vague
questions (2026-11-20), where "muốn rút đơn thôi học" was answered as how to submit one and "3.2 là loại gì" as a
language level.
"""

STUDENT_WORDING = (
    "Cách nói của sinh viên (chỉ để hiểu câu hỏi, không phải quy định): “rớt” là trượt (điểm F); “bị đuổi” là buộc "
    "thôi học; “slot” là chỗ trong lớp; “lố tín” là đăng ký vượt số tín chỉ tối đa; “ra trường” là tốt nghiệp; “học hè” "
    "là học kỳ hè; “nghỉ không phép” là vắng mặt không có lý do; “nguy cơ nghỉ học” là nguy cơ bị buộc thôi học; “rút đơn X” là rút lại đơn X đã nộp, không phải nộp "
    "đơn X (“muốn rút đơn thôi học” là đã nộp đơn xin thôi học nay muốn rút lại, khi viết lại câu hỏi phải giữ nghĩa này); một con số như 3.2 hay 2,5 hỏi kèm “loại gì” là điểm trung bình (thang 4) hỏi xếp loại, không phải bậc "
    "ngoại ngữ, trừ khi câu hỏi nhắc tới ngoại ngữ."
)
