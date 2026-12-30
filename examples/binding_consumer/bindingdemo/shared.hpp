// A type two extension modules wrap, under a name outside any anonymous namespace: each must hold its own type
// for it, not share the other's registry.
#ifndef BINDINGDEMO_SHARED_HPP
#define BINDINGDEMO_SHARED_HPP

namespace bindingdemo_fixture {
  struct shared {
    long long n;
  };

  inline shared make_shared()
  {
    return shared {1};
  }

  inline long long shared_n(const shared& s)
  {
    return s.n;
  }
} // namespace bindingdemo_fixture

#endif // BINDINGDEMO_SHARED_HPP
