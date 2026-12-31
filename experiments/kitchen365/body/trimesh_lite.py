import numpy as np
def prim(t, sz):
    """triangle mesh of a MuJoCo primitive: 2 sphere, 3 capsule, 4 ellipsoid, 5 cylinder, 6 box"""
    if t == 6:
        V = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * sz[:3]
        F = np.array([[0,1,3],[0,3,2],[4,6,7],[4,7,5],[0,4,5],[0,5,1],[2,3,7],[2,7,6],[0,2,6],[0,6,4],[1,5,7],[1,7,3]]); return V, F
    n = 24; a = np.arange(n) * 2 * np.pi / n
    if t in (3, 5):
        r, h = sz[0], sz[1] + (sz[0] if t == 3 else 0); V = np.concatenate([np.c_[r*np.cos(a), r*np.sin(a), 0*a-h], np.c_[r*np.cos(a), r*np.sin(a), 0*a+h], [[0,0,-h],[0,0,h]]])
        F = [];
        for i in range(n):
            j = (i+1)%n; F += [[i,j,n+j],[i,n+j,n+i],[2*n,j,i],[2*n+1,n+i,n+j]]
        return V, np.array(F)
    r = np.array([sz[0]]*3) if t == 2 else sz[:3]; b = np.linspace(-np.pi/2, np.pi/2, 13)
    V = np.array([[np.cos(p)*np.cos(q), np.cos(p)*np.sin(q), np.sin(p)] for p in b for q in a]) * r; F = []
    for i in range(12):
        for j in range(n):
            k = (j+1)%n; F += [[i*n+j,i*n+k,(i+1)*n+k],[i*n+j,(i+1)*n+k,(i+1)*n+j]]
    return V, np.array(F)
