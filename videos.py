import sys
import os
import gurobipy as gp
from gurobipy import GRB
import math

filepath = "" #Chemin qui mène au fichier data

def parse_input(filepath):
    """
    Analyse le fichier d'entrée et extrait les données du problème.
    """
    print(f"--- 🇫🇷 Analyse du fichier d'entrée : {filepath} ---")
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Erreur : Fichier non trouvé à {filepath}")
        sys.exit(1)

    line = lines.pop(0).split()
    V_count, E_count, R_count, C_count, Q = map(int, line)
    S = list(map(int, lines.pop(0).split()))

    if len(S) != V_count:
        print(f"Erreur : Attendue {V_count} tailles de vidéo, reçue {len(S)}")
        sys.exit(1)
    L_D = {}
    C_e_list = {}

    for e in range(E_count):
        endpoint_header_line = list(map(int, lines.pop(0).split()))

        L_D[e] = endpoint_header_line[0]

        num_connected_caches = endpoint_header_line[1]
        connected_caches = {}

        for _ in range(num_connected_caches):
            # Chaque ligne suivante contient une paire (c, l_c_e)
            cache_connection_line = list(map(int, lines.pop(0).split()))
            c_id = cache_connection_line[0]
            l_c_e = cache_connection_line[1]
            connected_caches[c_id] = l_c_e

        C_e_list[e] = connected_caches
    R = {}
    total_requests = 0

    for r in range(R_count):
        line = list(map(int, lines.pop(0).split()))
        v_r, e_r, n_r = line
        R[r] = (v_r, e_r, n_r)
        total_requests += n_r

    print(f"Analyse des données terminée. Total Requêtes: {total_requests}")
    return V_count, E_count, C_count, Q, S, L_D, C_e_list, R, total_requests
def build_and_solve_mip(data):
    """
    Construit le modèle MIP [VS] avec Gurobi et le résout.
    """
    V_count, E_count, C_count, Q, S, L_D, C_e_list, R, total_requests = data

    print("\n--- Construction du Modèle MIP Gurobi ---")

    try:
        m = gp.Model("VideoStreamingOptimization")

        m.setParam('MIPGap', 5e-3)
        m.setParam('TimeLimit', 3600) 
        m.setParam('LogFile', 'gurobi.log')

        x = m.addVars(V_count, C_count, vtype=GRB.BINARY, name="x")
        y = {}
        for r_id, (v_r, e_r, n_r) in R.items():
            for c_id in C_e_list[e_r]:
                y[r_id, c_id] = m.addVar(vtype=GRB.BINARY, name=f"y_{r_id}_{c_id}")
        K = 1000.0 / total_requests if total_requests > 0 else 0

        obj_expr = gp.LinExpr()
        for r_id, (v_r, e_r, n_r) in R.items():
            L_D_e = L_D[e_r]

            for c_id, L_c_e in C_e_list[e_r].items():
                saving = L_D_e - L_c_e

                if (r_id, c_id) in y:
                    obj_expr += n_r * saving * y[r_id, c_id]

        m.setObjective(-K * obj_expr, GRB.MINIMIZE)
        for c_id in range(C_count):
            m.addConstr(gp.quicksum(S[v_id] * x[v_id, c_id] for v_id in range(V_count)) <= Q, name=f"Capacite_{c_id}")
        for r_id, (v_r, e_r, n_r) in R.items():
            connected_caches_y = [y[r_id, c_id] for c_id in C_e_list[e_r] if (r_id, c_id) in y]
            
            m.addConstr(gp.quicksum(connected_caches_y) <= 1, name=f"Service_Max_1_{r_id}")
        for r_id, (v_r, e_r, n_r) in R.items():
            v_r_id = v_r 
            for c_id in C_e_list[e_r]:
                if (r_id, c_id) in y:
                    m.addConstr(y[r_id, c_id] <= x[v_r_id, c_id], name=f"Dependance_{r_id}_{c_id}")

        m.write("videos.mps")
        print("Génération du fichier 'videos.mps' réussie.")

        print("\n--- Résolution du Modèle (peut être long pour les grands jeux de données) ---")
        m.optimize()

        if m.status == GRB.OPTIMAL or (m.status == GRB.TIME_LIMIT and m.MIPGap <= 5e-3):
            print(f"\nOptimisation terminée. Statut: {m.status}, MIPGap: {m.MIPGap:.4%}")
            cached_videos = {}

            for c_id in range(C_count):
                cached_videos[c_id] = []
                for v_id in range(V_count):
                    # Vérifier si la variable x[v_id, c_id] est proche de 1
                    if x[v_id, c_id].X > 0.5:
                        cached_videos[c_id].append(v_id)

            return cached_videos

        elif m.status == GRB.INFEASIBLE:
            print("\nLe modèle est infaisable.")
            return None
        else:
            print(f"\nLe modèle s'est arrêté avec le statut {m.status}.")
            return None

    except gp.GurobiError as e:
        print(f'Erreur Gurobi code {e.errno}: {e}')
        return None
    except Exception as e:
        print(f"Une erreur est survenue : {e}")
        return None

# --- 3. SORTIE DE LA SOLUTION ---
def output_solution(cached_videos, C_count, output_filepath='videos.out'):
    """
    Génère le fichier de sortie videos.out au format requis.
    """
    print(f"\n--- Génération du fichier de sortie : {output_filepath} ---")

    if cached_videos is None:
        print("Pas de solution à générer.")
        return

    non_empty_caches = {c_id: v_list for c_id, v_list in cached_videos.items() if v_list}
    N = len(non_empty_caches)

    try:
        with open(output_filepath, 'w', encoding='utf-8') as f:
            f.write(f"{N}\n")

            for c_id in sorted(non_empty_caches.keys()):
                video_ids_str = ' '.join(map(str, non_empty_caches[c_id]))
                f.write(f"{c_id} {video_ids_str}\n")

        print(f"Solution générée avec succès dans {output_filepath}")

    except Exception as e:
        print(f"Erreur lors de l'écriture du fichier de sortie : {e}")


def main():
    # Ici on utilise directement la variable filepath
    if not os.path.isfile(filepath):
        print(f"Erreur : le fichier indiqué n'existe pas : {filepath}")
        sys.exit(1)

    print(f"✔ Fichier détecté : {filepath}")

    data = parse_input(filepath)
    cached_videos = build_and_solve_mip(data)
    output_solution(cached_videos, data[2])

if __name__ == "__main__":
    main()
