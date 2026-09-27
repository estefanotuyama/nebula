import { fireEvent, render, screen } from "@testing-library/react";

import { Button } from "./button";

test("forwards native button behavior", () => {
  const onClick = vi.fn();
  render(<Button onClick={onClick}>Continue</Button>);

  fireEvent.click(screen.getByRole("button", { name: "Continue" }));

  expect(onClick).toHaveBeenCalledOnce();
});
