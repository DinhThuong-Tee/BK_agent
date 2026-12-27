import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AskQuestion } from "../api/chat";
import { ActionCard } from "./registry";
import type { CardContext } from "./types";

const later = () => new Date(Date.now() + 600_000).toISOString();
const card = (questions: AskQuestion[], id = "q1") => ({ type: "ask_user" as const, question_id: id, questions, expires_at: later() });
const waitingOn = (id = "q1") => ({ question_id: id, expires_at: later(), expired: false });
const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: null, sessionId: "s1", busy: false, control: vi.fn(), answerCall: vi.fn(), ask: vi.fn(),
  liveQuestion: waitingOn(), answeredQuestions: {}, answerQuestion: vi.fn(), ...extra });

const WHEN: AskQuestion = {
  id: "when", question: "Bạn muốn học buổi nào?", header: "Buổi học", type: "single_choice", required: true,
  options: [{ label: "Tối thứ 6", recommended: true, description: "18:00–22:00" }, { label: "Sáng thứ 7", recommended: false }],
};
const SUBJECTS: AskQuestion = {
  id: "subjects", question: "Ôn môn nào?", type: "multi_choice", required: true,
  options: [{ label: "Giải tích", recommended: false }, { label: "Vật lý", recommended: false }, { label: "Tin học", recommended: false }],
};
const TITLE: AskQuestion = { id: "title", question: "Tên buổi học?", type: "text", required: true, options: [], placeholder: "Ví dụ: Ôn thi" };
const HOURS: AskQuestion = { id: "hours", question: "Mỗi buổi mấy giờ?", type: "number", required: true, options: [], min: 1, max: 4 };
const SAVE: AskQuestion = { id: "save", question: "Lập nháp luôn?", type: "confirm", required: true, options: [] };

describe("AskUserCard", () => {
  it("sends one choice on the press and turns read only with it", () => {
    const context = ctx();
    render(<ActionCard action={card([WHEN])} ctx={context} />);
    expect(screen.getByRole("status").textContent).toContain("đang chờ bạn trả lời");
    expect(screen.getByText("Nên chọn")).toBeTruthy();
    expect(screen.getByText("18:00–22:00")).toBeTruthy();
    expect(screen.queryByRole("radio")).toBeNull();  // no round mark: the press sends
    fireEvent.click(screen.getByRole("button", { name: /Tối thứ 6/ }));
    expect(context.answerQuestion).toHaveBeenCalledWith({ question_id: "q1", answers: { when: { value: "Tối thứ 6" } } }, "Tối thứ 6");
    expect(screen.queryByRole("button", { name: /Sáng thứ 7/ })).toBeNull();
    expect(screen.getByText("Tối thứ 6")).toBeTruthy();  // the answer, read only
  });

  it("answers yes/no on the press", () => {
    const context = ctx();
    render(<ActionCard action={card([SAVE])} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Không" }));
    expect(context.answerQuestion).toHaveBeenCalledWith({ question_id: "q1", answers: { save: { value: false } } }, "Không");
  });

  it("takes several questions of every kind, then Gửi sends them together", () => {
    const context = ctx();
    render(<ActionCard action={card([WHEN, SUBJECTS, TITLE, HOURS, SAVE])} ctx={context} />);
    fireEvent.click(screen.getByRole("radio", { name: /Sáng thứ 7/ }));  // several questions: a press only chooses
    expect(context.answerQuestion).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("checkbox", { name: /Vật lý/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: /Tin học/ }));
    fireEvent.change(screen.getByPlaceholderText("Ví dụ: Ôn thi"), { target: { value: "Ôn cuối kỳ" } });
    fireEvent.change(screen.getByPlaceholderText("Số từ 1 đến 4"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("radio", { name: "Đồng ý" }));
    fireEvent.click(screen.getByRole("button", { name: "Gửi" }));
    expect(context.answerQuestion).toHaveBeenCalledWith({
      question_id: "q1",
      answers: { when: { value: "Sáng thứ 7" }, subjects: { value: ["Vật lý", "Tin học"] }, title: { value: "Ôn cuối kỳ" },
                 hours: { value: 2 }, save: { value: true } },
    }, "Buổi học: Sáng thứ 7\nÔn môn nào?: Vật lý, Tin học\nTên buổi học?: Ôn cuối kỳ\nMỗi buổi mấy giờ?: 2\nLập nháp luôn?: Đồng ý");
  });

  it("moves and chooses in a radio group with the arrow keys, one Tab stop for the group", () => {
    render(<ActionCard action={card([WHEN, TITLE])} ctx={ctx()} />);
    const [evening, morning, own] = screen.getAllByRole("radio");
    expect([evening, morning, own].map(row => row.tabIndex)).toEqual([0, -1, -1]);
    evening.focus();
    fireEvent.keyDown(evening, { key: "ArrowDown" });
    expect(document.activeElement).toBe(morning);
    expect(morning.getAttribute("aria-checked")).toBe("true");
    expect([evening, morning, own].map(row => row.tabIndex)).toEqual([-1, 0, -1]);
    fireEvent.keyDown(morning, { key: "ArrowDown" });
    expect(document.activeElement).toBe(own);  // «Khác…» is reached, not opened: its box would take the focus
    expect(screen.queryByLabelText(/Câu trả lời khác/)).toBeNull();
    fireEvent.click(own);
    expect(screen.getAllByRole("radio").map(row => row.getAttribute("aria-checked"))).toEqual(["false", "false", "true"]);
    fireEvent.click(evening);
    expect(screen.getAllByRole("radio").map(row => row.getAttribute("aria-checked"))).toEqual(["true", "false", "false"]);
  });

  it("refuses a number out of bounds and a missing answer before sending", () => {
    const context = ctx();
    render(<ActionCard action={card([HOURS, TITLE])} ctx={context} />);
    const hours = screen.getByPlaceholderText("Số từ 1 đến 4");
    fireEvent.change(hours, { target: { value: "9" } });
    fireEvent.keyDown(hours, { key: "Enter" });  // Enter sends
    expect(screen.getByRole("alert").textContent).toContain("từ 1 đến 4");
    fireEvent.change(hours, { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi" }));
    expect(screen.getByRole("alert").textContent).toContain("cần câu trả lời");
    expect(context.answerQuestion).not.toHaveBeenCalled();
  });

  it("takes the student's own words in «Khác…», with Enter", () => {
    const context = ctx();
    render(<ActionCard action={card([WHEN])} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Khác…" }));
    const other = screen.getByLabelText(/Câu trả lời khác/);
    fireEvent.change(other, { target: { value: "Chiều Chủ nhật" } });
    fireEvent.keyDown(other, { key: "Enter" });
    expect(context.answerQuestion).toHaveBeenCalledWith({ question_id: "q1", answers: { when: { other: "Chiều Chủ nhật" } } }, "Chiều Chủ nhật");
  });

  it("shows every choice question as the same list of rows, «Khác…» last", () => {
    render(<ActionCard action={card([WHEN, SUBJECTS, SAVE])} ctx={ctx()} />);
    expect(screen.getAllByRole("radiogroup")).toHaveLength(2);  // one answer: the options, and yes/no too
    expect(screen.getAllByRole("radio").map(row => row.textContent)).toEqual(
      ["Tối thứ 6Nên chọn18:00–22:00", "Sáng thứ 7", "Khác…", "Đồng ý", "Không", "Khác…"]);
    expect(screen.getAllByRole("checkbox").map(row => row.textContent)).toEqual(["Giải tích", "Vật lý", "Tin học", "Khác…"]);
    expect(screen.queryByRole("textbox")).toBeNull();  // no box until «Khác…» is chosen
  });

  it("opens a box under «Khác…» when it is chosen, and Gửi sends what was typed", () => {
    const context = ctx();
    render(<ActionCard action={card([WHEN])} ctx={context} />);
    expect(screen.queryByRole("button", { name: "Gửi" })).toBeNull();  // one choice sends on the press
    fireEvent.click(screen.getByRole("button", { name: "Khác…" }));
    expect(screen.getByRole("button", { name: "Khác…" }).getAttribute("aria-expanded")).toBe("true");
    fireEvent.change(screen.getByLabelText(/Câu trả lời khác/), { target: { value: "Tối Chủ nhật" } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi" }));
    expect(context.answerQuestion).toHaveBeenCalledWith({ question_id: "q1", answers: { when: { other: "Tối Chủ nhật" } } }, "Tối Chủ nhật");
  });

  it("can be skipped", () => {
    const context = ctx();
    render(<ActionCard action={card([TITLE])} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Bỏ qua" }));
    expect(context.answerQuestion).toHaveBeenCalledWith({ question_id: "q1", skipped: true }, "Bỏ qua câu hỏi");
    expect(screen.getByText(/bỏ qua câu hỏi/)).toBeTruthy();
  });

  it("is still answerable when reloaded while it waits", () => {
    const context = ctx({ live: false });  // replayed from history, but GET …/messages says it waits
    render(<ActionCard action={card([WHEN])} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: /Sáng thứ 7/ }));
    expect(context.answerQuestion).toHaveBeenCalledOnce();
  });

  it("replays an answered card read only, with its answer, and never sends again", () => {
    const context = ctx({ live: false, liveQuestion: null, answeredQuestions: {
      q1: { status: "answered", answers: { when: { value: "Tối thứ 6" } }, at: "2026-12-18T10:00:00+07:00" } } });
    render(<ActionCard action={card([WHEN])} ctx={context} />);
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(screen.getByText("Tối thứ 6")).toBeTruthy();
  });

  it("says why a card closed: skipped, a message instead, expired, or another card", () => {
    const closed = (extra: Partial<CardContext>, id = "q1") => {
      const view = render(<ActionCard action={card([WHEN], id)} ctx={ctx({ liveQuestion: null, ...extra })} />);
      const text = view.container.textContent;
      view.unmount();
      return text;
    };
    expect(closed({ answeredQuestions: { q1: { status: "skipped", answers: {}, at: "" } } })).toContain("bỏ qua");
    expect(closed({ answeredQuestions: { q1: { status: "message", answers: {}, at: "" } } })).toContain("bằng tin nhắn");
    expect(closed({ liveQuestion: { ...waitingOn(), expired: true } })).toContain("hết hạn");
    expect(closed({ liveQuestion: waitingOn("q2") })).toContain("đã đóng");
  });

  it("waits while another turn runs", () => {
    render(<ActionCard action={card([WHEN])} ctx={ctx({ busy: true })} />);
    expect(screen.getByRole("button", { name: /Tối thứ 6/ }).hasAttribute("disabled")).toBe(true);
  });
});
