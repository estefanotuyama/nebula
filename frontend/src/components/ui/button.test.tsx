import { fireEvent, render, screen } from "@testing-library/react";

import { Button } from "./button";

test("forwards native button behavior", () => {
  const onClick = vi.fn();
  render(<Button onClick={onClick}>Continue</Button>);

  fireEvent.click(screen.getByRole("button", { name: "Continue" }));

  expect(onClick).toHaveBeenCalledOnce();
});

test("a busy button cannot be activated", () => {
  const onClick = vi.fn();
  render(
    <Button busy onClick={onClick}>
      Continue
    </Button>,
  );

  const button = screen.getByRole("button", { name: "Continue" });
  expect(button).toBeDisabled();
  fireEvent.click(button);
  expect(onClick).not.toHaveBeenCalled();
});
