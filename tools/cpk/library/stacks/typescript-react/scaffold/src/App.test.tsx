import { render, screen } from "@testing-library/react";
import { App } from "./App";

it("shows the project name", () => {
  render(<App />);
  expect(screen.getByRole("heading", { name: "{{name}}" })).toBeDefined();
});
