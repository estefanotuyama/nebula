"""
Generate a test fixture PDF that triggers all 16 Nebula block types.

Topic: Sorting Algorithms --a CS topic with enough depth to naturally
require formulas, code, diagrams, comparisons, timelines, analogies, etc.

Usage:
    cd backend && uv run python ../scripts/generate_test_pdf.py
"""

from fpdf import FPDF


def main():
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    def sanitize(text: str) -> str:
        """Replace unicode chars that Helvetica can't encode."""
        return text.replace("\u2014", "--").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2026", "...").replace("\u03b8", "theta").replace("\u03a9", "Omega").replace("\u0398", "Theta")

    def add_slide(title: str, bullets: list[str], notes: str = ""):
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 28)
        pdf.cell(0, 20, sanitize(title), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(5)
        pdf.set_font("Helvetica", "", 14)
        for bullet in bullets:
            pdf.multi_cell(0, 8, sanitize(f"  - {bullet}"), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
        if notes:
            pdf.ln(5)
            pdf.set_font("Helvetica", "I", 11)
            pdf.multi_cell(0, 7, sanitize(f"[Speaker Notes] {notes}"))

    # --- Slide 1: Title & Motivation ---
    add_slide(
        "Sorting Algorithms: From Theory to Practice",
        [
            "Why sorting matters in computer science",
            "Every database query, binary search, and file system depends on sorted data",
            "Understanding sorting = understanding algorithm design patterns",
        ],
        notes=(
            "Open with a motivating question: how does Google return billions of results "
            "in 0.3 seconds? Part of the answer is that data is pre-sorted and indexed. "
            "This should trigger a LEAD TEXT block and a DEFINITION callout."
        ),
    )

    # --- Slide 2: What is Sorting? ---
    add_slide(
        "Formal Definition of Sorting",
        [
            "Given a sequence of n elements a1, a2, ..., an",
            "Find a permutation such that a'1 <= a'2 <= ... <= a'n",
            "Stable sort: equal elements preserve their original relative order",
            "In-place sort: uses O(1) extra memory beyond the input array",
        ],
        notes=(
            "Define sorting formally. The formal definition should trigger a FORMULA block "
            "with LaTeX. Make sure to include the stability and in-place definitions as "
            "DEFINITION callouts."
        ),
    )

    # --- Slide 3: Bubble Sort ---
    add_slide(
        "Bubble Sort",
        [
            "Compare adjacent elements, swap if out of order",
            "Repeat until no swaps needed",
            "Time complexity: O(n^2) average and worst case",
            "Best case (already sorted): O(n) with early termination",
            "Space: O(1) --in-place",
        ],
        notes=(
            "This slide should generate a CODE block with a Python implementation, "
            "and a WORKED EXAMPLE that traces through bubble sort step by step "
            "on a small array like [5, 3, 1, 4, 2]."
        ),
    )

    # --- Slide 4: Bubble Sort --Python Implementation ---
    add_slide(
        "Bubble Sort --Implementation",
        [
            "def bubble_sort(arr):",
            "    n = len(arr)",
            "    for i in range(n):",
            "        swapped = False",
            "        for j in range(0, n - i - 1):",
            "            if arr[j] > arr[j + 1]:",
            "                arr[j], arr[j + 1] = arr[j + 1], arr[j]",
            "                swapped = True",
            "        if not swapped:",
            "            break",
        ],
        notes=(
            "Show this as a CODE block with language=python. "
            "The explanation should mention the early termination optimization."
        ),
    )

    # --- Slide 5: Merge Sort ---
    add_slide(
        "Merge Sort --Divide and Conquer",
        [
            "Divide the array into two halves",
            "Recursively sort each half",
            "Merge the two sorted halves",
            "Time: O(n log n) --always",
            "Space: O(n) --needs auxiliary array",
            "Stable sort",
        ],
        notes=(
            "This should trigger a TIMELINE block showing the divide-conquer-merge phases. "
            "Also generate an ANALOGY: merge sort is like sorting two piles of exams --"
            "you sort each pile separately, then merge by comparing the top of each pile."
        ),
    )

    # --- Slide 6: Merge Sort Recurrence ---
    add_slide(
        "Merge Sort --Recurrence Relation",
        [
            "T(n) = 2T(n/2) + O(n)",
            "T(1) = O(1)",
            "By the Master Theorem: T(n) = O(n log n)",
            "The log n factor comes from the depth of the recursion tree",
            "The n factor comes from the merge step at each level",
        ],
        notes=(
            "This MUST trigger a FORMULA block with proper LaTeX: "
            "T(n) = 2T(n/2) + \\Theta(n). Include variables table explaining T, n. "
            "Also add a PREDICT_REVEAL: 'What happens to merge sort's time complexity "
            "if the merge step took O(n^2) instead of O(n)?'"
        ),
    )

    # --- Slide 7: Quick Sort ---
    add_slide(
        "Quick Sort --Partition-Based Sorting",
        [
            "Choose a pivot element",
            "Partition: elements < pivot go left, elements > pivot go right",
            "Recursively sort the two partitions",
            "Average case: O(n log n)",
            "Worst case (already sorted + bad pivot): O(n^2)",
            "In-place, not stable",
        ],
        notes=(
            "This should trigger a DIAGRAM block (flowchart type) showing the "
            "partition process: choose pivot -> partition -> recurse left -> recurse right. "
            "Also trigger a MISCONCEPTION block: 'QuickSort is always faster than MergeSort' "
            "— refute with the O(n^2) worst case."
        ),
    )

    # --- Slide 8: Comparison of Sorting Algorithms ---
    add_slide(
        "Sorting Algorithm Comparison",
        [
            "Bubble Sort: O(n^2) avg, O(1) space, stable, simple",
            "Merge Sort: O(n log n) always, O(n) space, stable, divide & conquer",
            "Quick Sort: O(n log n) avg, O(log n) space, unstable, fastest in practice",
            "Insertion Sort: O(n^2) avg, O(1) space, stable, good for small/nearly sorted",
            "Heap Sort: O(n log n) always, O(1) space, unstable, guaranteed performance",
        ],
        notes=(
            "This MUST trigger a COMPARISON block (table layout) with columns for each "
            "algorithm and dimensions: Time (best/avg/worst), Space, Stable?, Use case. "
            "This is the core comparison that students always confuse."
        ),
    )

    # --- Slide 9: When to Use What ---
    add_slide(
        "Choosing the Right Sorting Algorithm",
        [
            "Small arrays (n < 20): Insertion Sort",
            "General purpose: Quick Sort (with median-of-three pivot)",
            "Guaranteed O(n log n): Merge Sort or Heap Sort",
            "Nearly sorted data: Insertion Sort or Timsort",
            "Stability required: Merge Sort",
            "Memory constrained: Heap Sort or Quick Sort",
        ],
        notes=(
            "Generate a KEY POINTS block summarizing the decision criteria. "
            "Also consider an INTERACTIVE block (toggle_comparison) to switch between "
            "'I need stability' vs 'I need speed' recommendations."
        ),
    )

    # --- Slide 10: The Lower Bound of Sorting ---
    add_slide(
        "Can We Do Better Than O(n log n)?",
        [
            "Comparison-based sorting lower bound: Omega(n log n)",
            "Proof via decision tree argument",
            "n! possible permutations -> decision tree has n! leaves",
            "Binary tree with n! leaves has height >= log2(n!)",
            "By Stirling: log2(n!) = Theta(n log n)",
            "Non-comparison sorts (counting, radix) can beat this!",
        ],
        notes=(
            "This should trigger a FORMULA block with the Stirling approximation. "
            "Also a PREDICT_REVEAL: 'Can any sorting algorithm beat O(n log n)?' "
            "with the answer about non-comparison sorts. "
            "Generate a QUIZ (multiple_choice): 'What is the lower bound for "
            "comparison-based sorting?' with options O(n), O(n log n), O(n^2), O(log n)."
        ),
    )

    # --- Slide 11: Counting Sort ---
    add_slide(
        "Counting Sort --Breaking the Barrier",
        [
            "Works when elements are integers in a known range [0, k]",
            "Count occurrences of each value",
            "Use cumulative counts to place elements",
            "Time: O(n + k), Space: O(k)",
            "Stable, not comparison-based",
            "Practical when k = O(n)",
        ],
        notes=(
            "Generate a CODE block with counting sort implementation. "
            "Also a WORKED EXAMPLE: trace counting sort on [4, 2, 2, 8, 3, 3, 1] "
            "with step-by-step count array and output array construction. "
            "Show a CALLOUT (warning) about when counting sort is NOT appropriate "
            "(when k >> n, e.g., sorting 10 elements in range [0, 1000000])."
        ),
    )

    # --- Slide 12: Summary & Big Picture ---
    add_slide(
        "Summary: Sorting in the Real World",
        [
            "Most languages use hybrid sorts (Timsort = merge + insertion)",
            "Python's sorted() uses Timsort",
            "Java uses dual-pivot quicksort for primitives, Timsort for objects",
            "The 'best' algorithm depends on your data and constraints",
            "Understanding the tradeoffs is more important than memorizing algorithms",
        ],
        notes=(
            "Generate a KEY POINTS block with final takeaways. "
            "Also generate a QUIZ (true_false): 'Python's built-in sort uses QuickSort' "
            "(answer: false, it uses Timsort). "
            "And an INTERACTIVE block (slider_chart): let the student adjust array size "
            "and see how O(n^2) vs O(n log n) scale differently --the insight is that "
            "the difference is negligible for n<50 but dramatic for n>1000."
        ),
    )

    import pathlib
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    output_path = repo_root / "docs" / "test-fixture-sorting-algorithms.pdf"
    pdf.output(str(output_path))
    print(f"Generated: {output_path}")


if __name__ == "__main__":
    main()
