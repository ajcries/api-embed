from flask import Flask, jsonify, request
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import concurrent.futures # For faster parallel fetching

api_app = Flask(__name__)
CORS(api_app)

BASE_URL = "https://hianime.to"
ANILIST_API = "https://graphql.anilist.co"

class ScraperEngine:
    def __init__(self):
        self.session = requests.Session()
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "x-requested-with": "XMLHttpRequest",
            "Referer": f"{BASE_URL}/home"
        }

    def get_poster_from_anilist(self, title):
        """Fetches high-quality poster from AniList using GraphQL."""
        query = '''
        query ($search: String) {
          Media (search: $search, type: ANIME) {
            coverImage {
              extraLarge
              large
            }
          }
        }
        '''
        variables = {'search': title}
        try:
            response = requests.post(ANILIST_API, json={'query': query, 'variables': variables}, timeout=2)
            data = response.json()
            return data['data']['Media']['coverImage']['large']
        except:
            # Fallback if AniList fails or no match found
            return "https://via.placeholder.com/400x600?text=No+Poster"

    def enrich_with_posters(self, anime_list):
        """Uses multi-threading to fetch posters for a list of anime quickly."""
        def fetch_poster(anime):
            anime['poster'] = self.get_poster_from_anilist(anime['title'])
            return anime

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            return list(executor.map(fetch_poster, anime_list))

    def get_schedule(self, date_str=None):
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")
        url = f"{BASE_URL}/ajax/schedule/list?tzOffset=0&date={date_str}"
        try:
            r = self.session.get(url, headers=self.headers)
            soup = BeautifulSoup(r.json().get("html", ""), "html.parser")
            anime_list = []
            for item in soup.select("li"):
                title_elem = item.select_one(".film-name")
                if title_elem and title_elem.find('a'):
                    link = title_elem.find('a')['href']
                    anime_list.append({
                        "title": title_elem.text.strip(),
                        "id": link.split("-")[-1].split("?")[0],
                        "time": item.select_one(".time").text.strip() if item.select_one(".time") else ""
                    })
            return self.enrich_with_posters(anime_list)
        except:
            return []

    def search_anime(self, keyword):
        url = f"{BASE_URL}/search?keyword={keyword}"
        try:
            r = self.session.get(url, headers=self.headers)
            soup = BeautifulSoup(r.text, "html.parser")
            results = []
            for item in soup.select(".flw-item"):
                name_link = item.select_one(".film-name a")
                if name_link:
                    results.append({
                        "title": name_link.text.strip(),
                        "id": name_link['href'].split("-")[-1].split("?")[0]
                    })
            return self.enrich_with_posters(results)
        except:
            return []

scraper = ScraperEngine()

@api_app.route('/api/schedule', methods=['GET'])
def api_schedule():
    return jsonify({"status": "success", "data": scraper.get_schedule()})

@api_app.route('/api/search', methods=['GET'])
def api_search():
    query = request.args.get('q')
    return jsonify({"status": "success", "data": scraper.search_anime(query)})

@api_app.route('/api/episodes/<anime_id>', methods=['GET'])
def api_episodes(anime_id):
    try:
        r = requests.get(f"{BASE_URL}/ajax/v2/episode/list/{anime_id}")
        soup = BeautifulSoup(r.json()["html"], "html.parser")
        eps = [{"number": e.get('data-number'), "id": e.get('data-id'), "title": e.get('title')} for e in soup.select(".ep-item")]
        return jsonify({"status": "success", "episodes": eps})
    except:
        return jsonify({"status": "error"})

if __name__ == "__main__":
    api_app.run(port=5000)