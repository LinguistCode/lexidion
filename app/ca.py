# SPDX-License-Identifier: GPL-3.0-or-later
"""Correspondence analysis (CA) of a contingency table and Ward hierarchical clustering of its
factor coordinates. Pure numpy; app/corpus.py builds the table (Corpus.contingency).

Notation (Greenacre 2017, ch. 4 and appendix A; Lebart, Piron & Morineau 2006):
N = I x J table of counts, n = its total, P = N / n, r = row masses (row sums of P),
c = column masses. The matrix of standardised residuals

    S = D_r^-1/2 (P - r c^T) D_c^-1/2,   s_ij = (p_ij - r_i c_j) / sqrt(r_i c_j),

has the singular value decomposition S = U D_sigma V^T. Its squared singular values are the
principal inertias (eigenvalues) lambda_k; their sum is the total inertia, chi^2 / n, which is also
the sum of the squared entries of S. Coordinates:

    standard coordinates   rows A = D_r^-1/2 U        columns B = D_c^-1/2 V
    principal coordinates  rows F = A D_sigma         columns G = B D_sigma

Each row (column) has the squared chi-square distance d_i^2 = sum_j (p_ij / r_i - c_j)^2 / c_j of
its profile to the average profile, and the inertia r_i d_i^2. On axis k:

    contribution (absolute)  ctr_ik = r_i f_ik^2 / lambda_k  (= u_ik^2; sums to 1 over the rows)
    squared cosine (relative contribution)  cos2_ik = f_ik^2 / d_i^2  (sums to 1 over all the axes)

Supplementary rows (columns) take no part in the decomposition. They are placed with the
transition formula: a supplementary row of profile h (counts on the active columns divided by their
sum) has principal coordinates f = h^T B (Greenacre 2017, chs. 12 and 14).

Ward clustering (Ward 1963) on principal coordinates weighted by the masses: the distance between
two points over all the axes is their chi-square distance, so the hierarchy is that of the profiles.
Merging clusters a and b increases the within-cluster inertia by

    Delta(a, b) = w_a w_b / (w_a + w_b) * ||g_a - g_b||^2

(g = centroid, w = mass), updated with the Lance & Williams (1967) formula. The heights of the
dendrogram are these increases; they sum to the inertia of the clustered points, i.e. the total
inertia when every axis is kept. This is the hierarchy of FactoMineR's HCPC without k-means
consolidation (Husson, Josse & Pagès 2010).

References
- Greenacre, M. (2017). Correspondence analysis in practice, 3rd edn. Boca Raton, FL: CRC Press.
- Lebart, L., Piron, M. & Morineau, A. (2006). Statistique exploratoire multidimensionnelle :
  visualisation et inférence en fouille de données, 4th edn. Paris: Dunod.
- Ward, J. H. (1963). Hierarchical grouping to optimize an objective function. Journal of the
  American Statistical Association 58(301), 236-244.
- Lance, G. N. & Williams, W. T. (1967). A general theory of classificatory sorting strategies:
  1. Hierarchical systems. The Computer Journal 9(4), 373-380.
- Müllner, D. (2011). Modern hierarchical, agglomerative clustering algorithms. arXiv:1109.2378.
- Husson, F., Josse, J. & Pagès, J. (2010). Principal component methods - hierarchical
  clustering - partitional clustering: why would we need to choose for visualizing data?
  Technical report, Agrocampus Ouest.
"""
from __future__ import annotations

import numpy as np

MAX_CLUSTER_POINTS = 5000   # Ward below keeps the n x n matrix of distances (200 MB for 5,000 points)


def _profiles_d2(N, c):
    """Squared chi-square distance of each row profile of N to the average profile c."""
    s = N.sum(axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        h = N / s
    return ((h - c) ** 2 / c).sum(axis=1)


def correspondence(N, row_sup=None, col_sup=None, tol=1e-10):
    """Correspondence analysis of the I x J table N (non-negative, no empty row or column).

    row_sup: S x J counts of supplementary rows on the active columns; col_sup: I x T counts of
    supplementary columns on the active rows. Returns a dict of arrays; contributions and squared
    cosines as fractions (not %). Axes whose eigenvalue is 0 (relative to the first, within tol)
    are dropped, so there are at most min(I, J) - 1 axes.

    Signs of axes are arbitrary in the SVD; they are fixed here so that the column with the largest
    contribution to the axis (largest |v_jk|) is on the positive side (deterministic results).
    """
    N = np.asarray(N, dtype=float)
    if N.ndim != 2 or min(N.shape) < 2:
        raise ValueError("Correspondence analysis needs at least two rows and two columns")
    if (N < 0).any():
        raise ValueError("Counts must not be negative")
    n = N.sum()
    P = N / n
    r = P.sum(axis=1)
    c = P.sum(axis=0)
    if (r <= 0).any() or (c <= 0).any():
        raise ValueError("Empty row or column in the table")
    sr, sc = np.sqrt(r), np.sqrt(c)
    S = (P - np.outer(r, c)) / np.outer(sr, sc)
    U, sv, Vt = np.linalg.svd(S, full_matrices=False)
    keep = sv > tol * max(sv[0], 1e-300) if sv.size and sv[0] > 0 else np.zeros(sv.shape, bool)
    keep[min(N.shape) - 1:] = False          # the trivial dimension
    K = int(keep.sum())
    U, sv, V = U[:, :K], sv[:K], Vt[:K].T
    for k in range(K):
        j = int(np.argmax(np.abs(V[:, k])))
        if V[j, k] < 0:
            U[:, k] *= -1
            V[:, k] *= -1
    eig = sv ** 2
    total = float((S ** 2).sum())            # = sum of all the eigenvalues = chi^2 / n
    A = U / sr[:, None]
    B = V / sc[:, None]
    F = A * sv
    G = B * sv
    d2r = _profiles_d2(N, c)
    d2c = _profiles_d2(N.T, r)
    with np.errstate(invalid="ignore", divide="ignore"):
        res = {
            "n": float(n), "r": r, "c": c, "sv": sv, "eig": eig, "total": total,
            "row": {"principal": F, "standard": A, "ctr": U ** 2, "cos2": F ** 2 / d2r[:, None],
                    "d2": d2r, "inertia": r * d2r},
            "col": {"principal": G, "standard": B, "ctr": V ** 2, "cos2": G ** 2 / d2c[:, None],
                    "d2": d2c, "inertia": c * d2c},
        }
    if row_sup is not None and len(row_sup):
        Ns = np.asarray(row_sup, dtype=float).reshape(-1, N.shape[1])
        res["row_sup"] = _supplementary(Ns, B, c)
    if col_sup is not None and np.size(col_sup):
        Ns = np.asarray(col_sup, dtype=float).reshape(N.shape[0], -1).T
        res["col_sup"] = _supplementary(Ns, A, r)
    return res


def _supplementary(Ns, std_other, avg):
    """Principal coordinates and squared cosines of supplementary profiles (rows of Ns) by the
    transition formula. A profile with no count gets NaN."""
    s = Ns.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        h = Ns / s[:, None]
        coord = h @ std_other
        d2 = ((h - avg) ** 2 / avg).sum(axis=1)
        cos2 = coord ** 2 / d2[:, None]
    return {"principal": coord, "cos2": cos2, "d2": d2, "n": s}


def ward(X, w):
    """Ward hierarchical clustering of the points X (n x q) with weights w (masses).

    Returns (merges, heights): merges[t] = (a, b) merged at step t, where ids < n are points and
    id n + t' is the cluster made at step t'; heights[t] = increase in within-cluster inertia
    Delta(a, b) (non-decreasing). Ties go to the first pair in row-major order (deterministic).
    """
    X = np.asarray(X, dtype=float)
    w = np.asarray(w, dtype=float)
    n = len(X)
    if n < 2:
        return np.zeros((0, 2), np.int64), np.zeros(0)
    if n > MAX_CLUSTER_POINTS:
        raise ValueError(f"Too many points to cluster ({n}; at most {MAX_CLUSTER_POINTS})")
    sq = (X ** 2).sum(axis=1)
    D = np.empty((n, n))
    for a in range(0, n, 500):               # by blocks: no second n x n matrix in memory
        s = slice(a, a + 500)
        d2 = np.maximum(sq[s, None] + sq - 2 * X[s] @ X.T, 0)
        D[s] = w[s, None] * w / (w[s, None] + w) * d2
    np.fill_diagonal(D, np.inf)
    # smallest distance of each row and its (first) column: a merge changes few of them, so the
    # clustering takes about n^2 operations instead of n^3 (Müllner 2011, the "generic" algorithm)
    near = D.argmin(axis=1)
    dist = D[np.arange(n), near]
    wt = w.copy()
    ids = np.arange(n)
    alive = np.ones(n, bool)
    merges = np.zeros((n - 1, 2), np.int64)
    heights = np.zeros(n - 1)
    for t in range(n - 1):
        i = int(np.argmin(dist))
        j = int(near[i])
        if i > j:
            i, j = j, i
        dij = D[i, j]
        merges[t] = (ids[i], ids[j])
        heights[t] = dij
        # Lance-Williams update for Ward's Delta: the new cluster takes slot i
        wi, wj = wt[i], wt[j]
        new = ((wi + wt) * D[i] + (wj + wt) * D[j] - wt * dij) / (wi + wj + wt)
        new[~alive] = np.inf
        D[i, :] = new
        D[:, i] = new
        D[i, i] = np.inf
        D[j, :] = np.inf
        D[:, j] = np.inf
        alive[j] = False
        wt[i] = wi + wj
        ids[i] = n + t
        dist[j] = np.inf
        closer = alive & ((new < dist) | ((new == dist) & (i < near)))
        lost = alive & ((near == i) | (near == j))      # their nearest cluster has changed
        lost[i] = True
        near[closer] = i
        dist[closer] = new[closer]
        for k in np.flatnonzero(lost):
            near[k] = int(np.argmin(D[k]))
            dist[k] = D[k, near[k]]
    return merges, heights


def cut(merges, n, k):
    """Cluster number (1..k) of each of the n points when the tree is cut into k clusters.
    Clusters are numbered in the order of the leaves of the dendrogram (see leaf_order)."""
    k = max(1, min(int(k), n))
    parent = np.arange(2 * n - 1)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for t in range(n - k):
        a, b = merges[t]
        parent[find(a)] = n + t
        parent[find(b)] = n + t
    roots = np.array([find(i) for i in range(n)])
    out = np.zeros(n, np.int64)
    seen: dict[int, int] = {}
    for leaf in leaf_order(merges, n):
        out[leaf] = seen.setdefault(int(roots[leaf]), len(seen) + 1)
    return out


def leaf_order(merges, n):
    """Order of the points along the dendrogram (each merge draws its first member on the left)."""
    if n == 1:
        return [0]
    children = {n + t: (int(a), int(b)) for t, (a, b) in enumerate(merges)}
    out, stack = [], [n + len(merges) - 1]
    while stack:
        x = stack.pop()
        if x < n:
            out.append(x)
        else:
            a, b = children[x]
            stack.extend((b, a))
    return out


def within(heights):
    """Within-cluster inertia W(k) for k = 1..n clusters (W(1) = inertia of the points, W(n) = 0)."""
    h = np.asarray(heights, dtype=float)
    n = len(h) + 1
    # k clusters remain after the first n - k merges
    csum = np.concatenate([[0.0], np.cumsum(h)])
    return np.array([csum[n - k] for k in range(1, n + 1)])


def suggest_k(heights):
    """Number of clusters suggested as in FactoMineR's HCPC (Husson, Josse & Pagès 2010): the k in
    [3, min(10, round(n / 2))] that minimises W(k) / W(k - 1); 2 when that range is empty."""
    W = within(heights)
    n = len(W)
    if n < 3:
        return n
    lo, hi = 3, min(10, round(n / 2), n - 1)   # round(): half to even, like R's round
    if hi < lo:
        return 2
    ks = np.arange(lo, hi + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        q = W[ks - 1] / W[ks - 2]
    q = np.where(np.isfinite(q), q, np.inf)
    return int(ks[int(np.argmin(q))])
