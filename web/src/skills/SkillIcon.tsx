// Icon nét mảnh cho từng skill tích hợp, chọn theo tên thư mục skills/<thư mục>/; thư mục chưa có icon dùng hình
// lấp lánh chung. Màu lấy từ currentColor (.connection-icon.skill).
const PATHS: Record<string, string[]> = {
  student_qa: ["M4 5.5A1.5 1.5 0 0 1 5.5 4H18a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-4 3v-3.5", "M9.5 9a2.5 2.5 0 1 1 3.3 2.4c-.5.2-.8.6-.8 1.1V13", "M12 15.5h.01"],
  personal_calendar: ["M5 6h14a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z", "M4 10h16M8 4v4M16 4v4", "M8 14h3"],
  academic_registration: ["M6 4h9l4 4v12H6Z", "M14 4v5h5", "m9 14 2 2 4-4"],
  timetable_lookup: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", "M12 7v5l3 2"],
  wayfinding: ["M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11Z", "M12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z"],
  student_requests: ["M4 6h16v12H4Z", "m4 7 8 6 8-6"],
  study_profile: ["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z", "M4.5 20a7.5 7.5 0 0 1 15 0"],
  academic_progress: ["M4 20h16", "M7 16v-4M12 16V8M17 16v-7"],
  student_workflows: ["M5 6h4v4H5ZM15 14h4v4h-4Z", "M9 8h4a2 2 0 0 1 2 2v4"],
  study_projects: ["M4 7a1 1 0 0 1 1-1h4l2 2h8a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1Z"],
  connections: ["M10 14a4 4 0 0 0 5.7 0l2.8-2.8a4 4 0 0 0-5.7-5.7l-1 1", "M14 10a4 4 0 0 0-5.7 0l-2.8 2.8a4 4 0 0 0 5.7 5.7l1-1"],
  custom_skills: ["M12 4v16M4 12h16"],
  document_reader: ["M7 4h7l4 4v12H7Z", "M14 4v4h4", "M10 12h5M10 15.5h5"],
};
const SPARKLE = ["M12 4c.5 4 2 5.5 6 6-4 .5-5.5 2-6 6-.5-4-2-5.5-6-6 4-.5 5.5-2 6-6Z"];

export function SkillIcon({ folder }: { folder?: string | null }) {
  const paths = (folder && PATHS[folder]) || SPARKLE;
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.7"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths.map(d => <path key={d} d={d} />)}
    </svg>
  );
}
