import random


def unique_dims_in_range(ndim, length, seed=None):
    if seed is not None:
        random.seed(seed)
    actual = min(length, ndim)
    if actual <= 0:
        return []
    return sorted(random.sample(range(0, ndim), actual))


def normalize_dim(d, ndim):
    return d + ndim if d < 0 else d


def normalize_dims(dims, ndim):
    return [normalize_dim(d, ndim) for d in dims]
