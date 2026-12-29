// A small language of chemical reactions through every library, which exits non-zero on a wrong answer. With the
// repositories side by side:
//   g++ -std=c++20 -O1 -I real-regex/include -I scilex/include -I NumericAL/include -I LogicAL/include
//       -I AlgebraicAL/include reactions.cpp -o reactions -pthread
//   REAL + SciLex: text -> tokens               LogicAL: the least integer coefficients (search)
//   AlgebraicAL: exact kernel over Q            NumericAL: the dynamics, exp(K t)
#include <cmath>
#include <cstdio>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

#include <algebraical/algebraical.hpp>
#include <logical/csp/csp.hpp>
#include <numerical/numerical.hpp>
#include <scilex/scilex.hpp>

namespace alg = algebraical;
namespace csp = logical::csp;
namespace num = numerical;

// ---- What the author of any language writes: diagnostics, cursor, tree, bridges between types ----
struct dsl_error : std::runtime_error
{
  scilex::position where;
  dsl_error(const std::string& what,
            scilex::position   p)
    : std::runtime_error(std::to_string(p.line) + ":" + std::to_string(p.column) + ": " + what), where(p)
  {}
};

class cursor
{
public:

  cursor(const scilex::lexer& lx,
         std::string_view     src) : tokens_(lx.tokenize(src, scilex::eof_policy::append))
  {}
  [[nodiscard]] const scilex::token& peek() const
  {
    return tokens_[at_];
  }

  [[nodiscard]] bool done() const
  {
    return peek().kind == scilex::end_of_input;
  }

  bool accept(int kind)
  {
    if (peek().kind != kind) { return false; } ++at_; return true;
  }

  scilex::token expect(int         kind,
                       const char* name)
  {
    if (peek().kind != kind) {
      throw dsl_error(std::string("expected ") + name + ", found '" + std::string(peek().lexeme) + "'", peek().start);
    }
    return tokens_[at_++];
  }

private:

  std::vector<scilex::token> tokens_;
  std::size_t                at_ {0};
};

using int_rows = std::vector<std::vector<std::int64_t>>; // the one form the three AL libraries take

template <class R>
constexpr alg::matrix<R> to_exact(const int_rows& rows)
{
  std::vector<R> entries;
  for (const auto& r : rows) { for (const auto v : r) { entries.push_back(R {alg::integer {v}}); } }
  return alg::matrix<R> {rows.size(), rows.empty() ? 0 : rows.front().size(), std::move(entries), {}};
}

// ---- The language of reactions itself ----
struct term { std::string species; scilex::position where; };
struct reaction { std::string name; std::vector<term> left, right; double rate; };
enum kind { ws, comment, kw_reaction, arrow, plus, colon, at, number, name };

const scilex::lexer& reaction_lexer()
{
  static const scilex::lexer lx {std::vector<scilex::rule> {
                                   {.kind = ws, .pattern = real::regex(R"(\s+)"), .skip = true},
                                   {.kind = comment, .pattern = real::regex("#[^\n]*"), .skip = true},
                                   {.kind = kw_reaction, .pattern = real::regex("reaction")},
                                   {.kind = arrow, .pattern = real::regex("->")},
                                   {.kind = plus, .pattern = real::regex(R"(\+)")},
                                   {.kind = colon, .pattern = real::regex(":")},
                                   {.kind = at, .pattern = real::regex("@")},
                                   {.kind = number, .pattern = real::regex(R"([0-9]+(\.[0-9]+)?)")},
                                   {.kind = name, .pattern = real::regex("[A-Za-z][A-Za-z0-9]*")}}};
  return lx;
}

std::vector<term> parse_side(cursor& c)
{
  std::vector<term> out;
  do { const auto t {c.expect(name, "a species")}; out.push_back({std::string(t.lexeme), t.start}); } while (c.accept(plus));
  return out;
}

std::vector<reaction> parse(std::string_view src)
{
  cursor                c {reaction_lexer(), src};
  std::vector<reaction> out;
  while (!c.done()) {
    c.expect(kw_reaction, "'reaction'");
    reaction r {.name = std::string(c.expect(name, "a name").lexeme), .left = {}, .right = {}, .rate = 0.0};
    c.expect(colon, "':'");
    r.left = parse_side(c);
    c.expect(arrow, "'->'");
    r.right = parse_side(c);
    if (c.accept(at)) { r.rate = std::stod(std::string(c.expect(number, "a rate").lexeme)); }
    out.push_back(std::move(r));
  }
  return out;
}

std::map<std::string, std::int64_t> atoms(const term& t)
{
  static const real::regex            element {"([A-Z][a-z]?)([0-9]*)"};
  std::map<std::string, std::int64_t> out;
  std::size_t                         read    {0};
  for (const auto& m : element.find_iter(t.species)) {
    out[std::string(m[1])] += m[2].empty() ? 1 : std::stoll(std::string(m[2]));
    read                   += m[0].size();
  }
  if (read != t.species.size()) { throw dsl_error("unreadable formula '" + t.species + "'", t.where); }
  return out;
}

// A row for each element, a column for each species; products count as negative.
int_rows composition(const reaction& r)
{
  std::map<std::string, std::vector<std::int64_t>> by_element;
  const std::size_t                                n {r.left.size() + r.right.size()};
  for (std::size_t j {0}; j < n; ++j) {
    const bool is_left {j < r.left.size()};
    for (const auto& [e, k] : atoms(is_left ? r.left[j] : r.right[j - r.left.size()])) {
      auto& row {by_element[e]};
      row.resize(n);
      row[j] = is_left ? k : -k;
    }
  }
  int_rows out;
  for (auto& [e, row] : by_element) { out.push_back(std::move(row)); }
  return out;
}

struct balance { std::size_t freedom; std::vector<std::int64_t> coefficients; bool proven; };

// Exact first (the kernel's dimension), then search (the least integer solution, every coefficient at least 1).
constexpr balance balance_equation(const int_rows& rows)
{
  const auto kernel {alg::kernel(to_exact<alg::rational>(rows))};
  if (kernel.columns() == 0) { return {0, {}, true}; }
  csp::model            m;
  std::vector<csp::var> x;
  for (std::size_t j {0}; j < rows.front().size(); ++j) { x.push_back(m.int_var(1, 60)); }
  csp::linear_expr total;
  for (const auto v : x) { total = total + v; }
  for (const auto& row : rows) {
    csp::linear_expr e;
    for (std::size_t j {0}; j < row.size(); ++j) { e = e + row[j] * csp::linear_expr {x[j]}; }
    m.add(e == csp::linear_expr {0});
  }
  m.minimize(total);
  const auto r {csp::solve(m)};
  return {kernel.columns(), r.status == csp::status::optimal ? r.values : std::vector<std::int64_t> {}, r.status == csp::status::optimal};
}

// CH4 + O2 -> CO2 + H2O, balanced and proven minimal by the compiler.
constexpr bool methane()
{
  const balance b {balance_equation({{1, 0, -1, 0}, {4, 0, 0, -2}, {0, 2, -2, -1}})};
  return b.freedom == 1 && b.proven && b.coefficients == std::vector<std::int64_t> {1, 2, 1, 2};
}

#ifndef NO_CONSTEXPR
static_assert(methane());
#endif

int failures {0}; // answers that are not the known ones

void check(bool        right,
           const char* what)
{
  if (!right) { ++failures; std::printf("WRONG: %s\n", what); }
}

void report_balance(const reaction&                  r,
                    const std::vector<std::int64_t>& known)
{
  const balance b {balance_equation(composition(r))};
  check(b.proven && b.coefficients == known, r.name.c_str());
  std::printf("%-11s", r.name.c_str());
  if (b.coefficients.empty()) { std::printf(": no solution (kernel of dimension %zu)\n", b.freedom); return; }
  for (std::size_t j {0}; j < b.coefficients.size(); ++j) {
    const bool left {j < r.left.size()};
    std::printf("%s%lld %s", j == 0 ? ": " : (j == r.left.size() ? " -> " : " + "), static_cast<long long>(b.coefficients[j]),
                (left ? r.left[j] : r.right[j - r.left.size()]).species.c_str());
  }
  std::printf("   [exact kernel of dimension %zu, proven minimum]\n", b.freedom);
}

// A first-order network, x' = K x. Its conservation laws are the exact kernel of N^T, checked on exp(K t) x0.
void report_kinetics(const std::vector<reaction>& rs,
                     double                       t)
{
  std::map<std::string, std::size_t> index;
  for (const auto& r : rs) { index.try_emplace(r.left[0].species, index.size()); index.try_emplace(r.right[0].species, index.size()); }
  const std::size_t   n {index.size()};
  int_rows            transposed(rs.size(), std::vector<std::int64_t>(n));
  std::vector<double> k(n * n);
  for (std::size_t i {0}; i < rs.size(); ++i) {
    const std::size_t a {index.at(rs[i].left[0].species)};
    const std::size_t b {index.at(rs[i].right[0].species)};
    transposed[i][a] -= 1;
    transposed[i][b] += 1;
    k[a * n + a]     -= rs[i].rate * t;
    k[b * n + a]     += rs[i].rate * t;
  }
  std::vector<double> start(n);
  start[0] = 1.0;
  const num::vector<double> x0   {num::buffer<double>(start.begin(), start.end())};
  const num::vector<double> x    {num::expm(num::matrix<double> {n, n, k}) * x0};
  const auto                laws {alg::kernel(to_exact<alg::rational>(transposed))};
  for (const auto& [s, i] : index) { std::printf("  %s(%.0f) = %.12f\n", s.c_str(), t, x[i]); }
  for (std::size_t l {0}; l < laws.columns(); ++l) {
    double before {0.0};
    double after  {0.0};
    for (std::size_t i {0}; i < n; ++i) { before += laws(i, l).to_double() * x0[i]; after += laws(i, l).to_double() * x[i]; }
    std::printf("  exact law %zu: numerical gap %.1e\n", l + 1, std::abs(after - before));
    check(std::abs(after - before) < 1e-14, "the conserved total");
  }
  // A -> B -> C at rates 0.3 and 0.1, from A = 1.
  const double a {std::exp(-0.3 * t)};
  const double b {1.5 * (std::exp(-0.1 * t) - a)};
  check(laws.columns() == 1, "one conservation law");
  check(std::abs(x[index.at("A")] - a) < 1e-14 && std::abs(x[index.at("B")] - b) < 1e-14, "the closed form of A and B");
}

int main()
{
  const std::vector<std::vector<std::int64_t>> known {{1, 2, 1, 2}, {4, 3, 2}, {2, 16, 2, 2, 8, 5}, {3, 2, 2, 1}, {}};
  std::size_t                                  at    {0};
  for (const auto& r : parse("reaction methane: CH4 + O2 -> CO2 + H2O\n"
                             "reaction iron: Fe + O2 -> Fe2O3   # rust\n"
                             "reaction permanganate: KMnO4 + HCl -> KCl + MnCl2 + H2O + Cl2\n"
                             "reaction ambiguous: C + O2 -> CO + CO2\n"
                             "reaction false: H2 -> O2\n")) {
    report_balance(r, known[at++]);
  }
  std::puts("network A -> B -> C:");
  report_kinetics(parse("reaction one: A -> B @ 0.3\nreaction two: B -> C @ 0.1\n"), 10.0);
  std::string diagnostic;
  try { parse("reaction x: A -> -> B"); } catch (const dsl_error& e) { diagnostic = e.what(); }
  std::printf("diagnostic: %s\n", diagnostic.c_str());
  check(diagnostic == "1:18: expected a species, found '->'", "the diagnostic and its position");
  return failures == 0 ? 0 : 1;
}
