/*!
 * \file example/core/floating_point.hpp
 * \brief Refuses a build that assumes no NaN and no infinity: the library's refusals of such inputs would be compiled away.
 *
 *        Written by SciForge's tools/sync_core.py from core/floating_point.hpp: change it there.
 */
#ifndef EXAMPLE_CORE_FLOATING_POINT_HPP
#define EXAMPLE_CORE_FLOATING_POINT_HPP

#if defined(__FAST_MATH__) || (defined(__FINITE_MATH_ONLY__) && __FINITE_MATH_ONLY__) || defined(_M_FP_FAST)
#  error "example: -ffast-math, -ffinite-math-only and /fp:fast compile away the checks this library's answers rest on"
#endif

#endif // EXAMPLE_CORE_FLOATING_POINT_HPP
