import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";
import { resetPopups } from "./layout/popup";

afterEach(() => {
  cleanup();
  resetPopups();
  localStorage.clear();
  delete document.documentElement.dataset.theme;
  delete document.documentElement.dataset.text;
  delete document.documentElement.dataset.density;
});

// jsdom has no <dialog> methods.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true; };
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false; };
