export interface PythonExample {
  id: string;
  title: string;
  suggestedProjectName: string;
  description: string;
  code: string;
}

/**
 * Curated sample Python programs for the verification workspace.
 * These are unverified demonstration inputs — not pre-verified results.
 */
export const PYTHON_EXAMPLES: readonly PythonExample[] = [
  {
    id: 'factorial',
    title: 'Factorial',
    suggestedProjectName: 'Factorial Implementation',
    description: 'Recursive factorial calculation for non-negative integers.',
    code: `def factorial(n: int) -> int:
    if n < 0:
        raise ValueError("n must be non-negative")
    if n <= 1:
        return 1
    return n * factorial(n - 1)
`,
  },
  {
    id: 'binary-search',
    title: 'Binary Search',
    suggestedProjectName: 'Binary Search Implementation',
    description: 'Iterative binary search returning the target index or -1.',
    code: `def binary_search(nums: list[int], target: int) -> int:
    left, right = 0, len(nums) - 1
    while left <= right:
        mid = (left + right) // 2
        if nums[mid] == target:
            return mid
        if nums[mid] < target:
            left = mid + 1
        else:
            right = mid - 1
    return -1
`,
  },
  {
    id: 'palindrome',
    title: 'Palindrome Checker',
    suggestedProjectName: 'Palindrome Checker',
    description: 'Case-insensitive alphanumeric palindrome check.',
    code: `def is_palindrome(text: str) -> bool:
    cleaned = "".join(ch.lower() for ch in text if ch.isalnum())
    return cleaned == cleaned[::-1]
`,
  },
  {
    id: 'prime-checker',
    title: 'Prime Number Checker',
    suggestedProjectName: 'Prime Number Checker',
    description: 'Checks whether an integer greater than 1 is prime.',
    code: `def is_prime(n: int) -> bool:
    if n <= 1:
        return False
    for divisor in range(2, int(n ** 0.5) + 1):
        if n % divisor == 0:
            return False
    return True
`,
  },
  {
    id: 'fibonacci',
    title: 'Fibonacci',
    suggestedProjectName: 'Fibonacci Sequence',
    description: 'Iterative nth Fibonacci number computation.',
    code: `def fibonacci(n: int) -> int:
    if n < 0:
        raise ValueError("n must be non-negative")
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a
`,
  },
] as const;
