from playwright.sync_api import Page, expect


def creer_utilisateur(page: Page, nom: str, email: str, role: str = "user"):
    page.get_by_label("Nom", exact=True).fill(nom)
    page.get_by_label("Email").fill(email)
    page.get_by_label("Rôle").select_option(role)
    page.get_by_role("button", name="Créer l'utilisateur").click()
    expect(page.get_by_text("Utilisateur créé.")).to_be_visible()


def creer_salle(page: Page, nom: str, capacite: int):
    page.get_by_label("Nom de la salle").fill(nom)
    page.get_by_label("Capacité").fill(str(capacite))
    page.get_by_role("button", name="Créer la salle").click()


def test_admin_cree_une_salle(page: Page):
    page.goto("/")
    creer_utilisateur(page, "Zoé", "zoe@example.com", "admin")
    page.get_by_label("Utilisateur courant").select_option("Zoé (admin)")
    creer_salle(page, "Salle A", 10)
    expect(page.get_by_text("Salle créée.")).to_be_visible()
    expect(page.get_by_label("Liste des salles")).to_contain_text("Salle A")


def test_utilisateur_simple_ne_peut_pas_creer_de_salle(page: Page):
    page.goto("/")
    creer_utilisateur(page, "Alice", "alice@example.com")
    page.get_by_label("Utilisateur courant").select_option("Alice (user)")
    creer_salle(page, "Salle B", 10)
    expect(page.get_by_role("alert")).to_contain_text("403")