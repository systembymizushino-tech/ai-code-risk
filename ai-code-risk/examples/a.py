def median(l):
    l = sorted(l)
    n = len(l)
    if n % 2:
        return l[n // 2]
    return (l[n // 2 - 1] + l[n // 2]) / 2
