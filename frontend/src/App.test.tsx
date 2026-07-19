import { render, screen } from "@testing-library/react";

import App from "./App";

test("renders the blank shell", () => {
  render(<App />);

  expect(screen.getByRole("main", { name: "Nebula" })).toBeEmptyDOMElement();
});
