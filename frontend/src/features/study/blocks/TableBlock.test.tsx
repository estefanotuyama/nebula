import { render, screen, within } from "@testing-library/react";

import type { CanvasBlock } from "../types";
import { TableBlock } from "./TableBlock";

test("the saved recursion trace keeps each return value in its own accessible column", () => {
  const block: CanvasBlock = {
    id: "recursion-trace",
    position: 0,
    type: "table",
    revision: 1,
    status: "active",
    semantic_label: "Rastreamento de soma_ate(3)",
    payload: {
      title: "Rastreamento de `soma_ate(3)`",
      columns: ["Momento", "O que acontece", "Valor devolvido"],
      rows: [
        { cells: ["Descida", "`soma_ate(3)` espera por `3 + soma_ate(2)`. Depois, `soma_ate(2)` espera por `2 + soma_ate(1)`.", "Ainda não há valor para a chamada externa."] },
        { cells: ["Caso-base", "`soma_ate(1)` chama `soma_ate(0)`. O caso-base é alcançado.", "`soma_ate(0)` devolve `0`."] },
        { cells: ["Volta 1", "A chamada de `soma_ate(1)` retoma e calcula `1 + 0`.", "`soma_ate(1)` devolve `1`."] },
      ],
    },
    source_refs: [],
    degraded_from: null,
  };

  render(<TableBlock block={block} />);

  expect(screen.getByRole("heading", { name: "Rastreamento de soma_ate(3)" })).toBeInTheDocument();
  const table = screen.getByRole("table");
  expect(within(table).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual([
    "Momento", "O que acontece", "Valor devolvido",
  ]);
  const rows = within(table).getAllByRole("row");
  expect(rows).toHaveLength(4);
  expect(within(rows[1]).getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
    "Descida", "soma_ate(3) espera por 3 + soma_ate(2). Depois, soma_ate(2) espera por 2 + soma_ate(1).", "Ainda não há valor para a chamada externa.",
  ]);
  expect(within(rows[3]).getByRole("cell", { name: /soma_ate\(1\) devolve 1/ })).toBeInTheDocument();
});
