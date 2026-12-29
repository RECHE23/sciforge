// NumericAL and AlgebraicAL in one program, which exits non-zero on a wrong answer. With the repositories side by side:
//   g++ -std=c++20 -O2 -I NumericAL/include -I AlgebraicAL/include certification.cpp -o certification -pthread
// NumericAL solves in floating point; AlgebraicAL bounds the error exactly (if |I - C A| < 1, then
// |x - x*| <= |C (b - A x)| / (1 - |I - C A|)). The bound is itself an exact rational.
#include <algebraical/algebraical.hpp>
#include <numerical/numerical.hpp>
#include <chrono>
#include <cstdio>
#include <optional>
using Q  = algebraical::rational;
using QM = algebraical::matrix<Q>;

QM exact(const numerical::matrix<double>& m,
         std::size_t                      columns)
{
  std::vector<Q> e;
  for (std::size_t i {0}; i < m.rows(); ++i) { for (std::size_t j {0}; j < columns; ++j) { e.push_back(Q::from_double(m(i, j))); } }
  return QM {m.rows(), columns, std::move(e), {}};
}

Q norm(const QM& m)
{
  Q best {0};
  for (std::size_t i {0}; i < m.rows(); ++i) { Q s {0}; for (std::size_t j {0}; j < m.columns(); ++j) { s += abs(m(i, j)); } if (best < s) { best = s; } }
  return best;
}

struct solved { numerical::vector<double> x; std::optional<Q> bound; };
solved certified_solve(const numerical::matrix<double>& a,
                       const numerical::vector<double>& b)
{
  auto              x {numerical::solve(a, b)};
  const std::size_t n {a.rows()};
  std::vector<Q>    xe, be;
  for (std::size_t i {0}; i < n; ++i) { xe.push_back(Q::from_double(x[i])); be.push_back(Q::from_double(b[i])); }
  const QM A     {exact(a, n)}, C {exact(numerical::inverse(a), n)}, X {n, 1, xe, {}}, B {n, 1, be, {}};
  const Q  alpha {norm(QM::identity(n, {}) - C * A)};
  if (!(alpha < Q {1})) { return {x, std::nullopt}; }
  return {x, norm(C * (B - A * X)) / (Q {1} - alpha)};
}

int main()
{
  bool right {true};
  for (const std::size_t n : {4U, 8U, 11U, 12U, 14U}) {
    std::vector<double> h(n * n), ones(n, 1.0);
    for (std::size_t i {0}; i < n; ++i) { for (std::size_t j {0}; j < n; ++j) { h[i * n + j] = 1.0 / static_cast<double>(i + j + 1); } }
    const numerical::matrix<double> a    {n, n, h};
    const numerical::vector<double> b    {numerical::buffer<double>(ones.begin(), ones.end())};
    const auto                      t0   {std::chrono::steady_clock::now()};
    const solved                    s    {certified_solve(a, b)};
    const double                    ms   {std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count()};
    const QM                        star {solve(exact(a, n), QM {n, 1, std::vector<Q>(n, Q {1}), {}})};
    Q                               err  {0};
    Q                               big  {0};
    for (std::size_t i {0}; i < n; ++i) {
      const Q d {abs(star(i, 0) - Q::from_double(s.x[i]))};
      if (err < d) { err = d; }
      if (big < abs(star(i, 0))) { big = abs(star(i, 0)); }
    }
    std::printf("n=%2zu  true relative error %.1e", n, (err / big).to_double());
    if (s.bound) { std::printf("  proven bound %.1e (%s)", (*s.bound / big).to_double(), err <= *s.bound ? "holds" : "BROKEN"); }
    else { std::printf("  no certificate: no guarantee"); }
    std::printf("  %.1f ms\n", ms);
    // A Hilbert matrix is solved with a proof up to 8; from 14 its condition number is past what doubles hold.
    right = right && (s.bound ? err <= *s.bound : n > 8) && (n < 14 || !s.bound);
  }
  return right ? 0 : 1;
}
