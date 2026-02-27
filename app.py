import os
import requests
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv

# Importación de la nueva librería oficial de Google
from google import genai

# --- INICIALIZACIÓN ---
print("\n=== INICIANDO SERVIDOR ===")
load_dotenv()

app = Flask(__name__)

NEWS_API_KEY = os.getenv('NEWS_API_KEY')
YOUTUBE_API_KEY = os.getenv('YOUTUBE_API_KEY')
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')

# Configuración con el nuevo SDK
if GEMINI_API_KEY:
    client = genai.Client(api_key=GEMINI_API_KEY)
else:
    client = None

# --- FUNCIONES DE APIS ---

def get_news(query):
    if not NEWS_API_KEY: return []
    # Pedimos hasta 30 noticias para el medidor realista
    url = f"https://newsapi.org/v2/everything?q={query}&language=es&sortBy=publishedAt&pageSize=30&apiKey={NEWS_API_KEY}"
    try:
        response = requests.get(url)
        if response.status_code == 200:
            return response.json().get('articles', [])
    except Exception:
        pass
    return []

def get_videos(query):
    if not YOUTUBE_API_KEY: return []
    url = f"https://www.googleapis.com/youtube/v3/search?part=snippet&q={query} trailer gameplay&type=video&maxResults=4&key={YOUTUBE_API_KEY}"
    try:
        response = requests.get(url)
        if response.status_code == 200:
            videos = []
            for item in response.json().get('items', []):
                videos.append({
                    'title': item['snippet']['title'],
                    'video_id': item['id']['videoId'],
                    'channel': item['snippet']['channelTitle']
                })
            return videos
    except Exception:
        pass
    return []

def get_cheapshark_deals(query):
    search_url = f"https://www.cheapshark.com/api/1.0/games?title={query}&limit=10"
    STORES = {
        "1": "Steam", "2": "GamersGate", "3": "GreenManGaming", "4": "Amazon",
        "7": "GOG", "8": "EA App", "11": "Humble", "13": "Ubisoft", 
        "15": "Fanatical", "24": "Epic Games", "25": "Epic Games"
    }
    
    try:
        search_response = requests.get(search_url).json()
        if not search_response: return []
            
        games_data = []
        for game in search_response:
            game_id = game['gameID']
            real_game_name = game['external']
            thumb = game.get('thumb', '')
            
            deal_url = f"https://www.cheapshark.com/api/1.0/games?id={game_id}"
            deal_data = requests.get(deal_url).json()
            
            deals = []
            for deal in deal_data['deals'][:3]:
                store_name = STORES.get(deal['storeID'], f"Tienda {deal['storeID']}")
                deals.append({
                    'store': store_name,
                    'price': deal['price'],
                    'retail_price': deal['retailPrice'],
                    'savings': round(float(deal['savings']), 1),
                    'currency': 'USD'
                })
                
            if deals:
                games_data.append({
                    'game_name': real_game_name,
                    'thumb': thumb,
                    'deals': deals
                })
                
        return games_data
    except Exception:
        return []

def get_ai_analysis(query):
    if not client: 
        return "Falta configurar la clave de IA en el archivo .env."
        
    try:
        prompt = f"Actúa como un crítico de videojuegos experto y sarcástico. Dame tu opinión detallada sobre el juego '{query}'. Estructura tu respuesta en 2 o 3 párrafos claros y dime si vale la pena jugarlo hoy. ES OBLIGATORIO QUE RESPONDAS COMPLETAMENTE EN ESPAÑOL."
        
        # Nueva sintaxis para generar contenido
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        return response.text
    except Exception as e:
        error_real = str(e)
        print(f"❌ ERROR IA: {error_real}")
        return f"Error técnico de IA: {error_real[:80]}..."

# --- ÚNICA RUTA PRINCIPAL ---

@app.route('/', methods=['GET', 'POST'])
def dashboard():
    data = {}
    
    if request.method == 'POST':
        game_query = request.form.get('game')
        
        news = get_news(game_query)
        videos = get_videos(game_query)
        prices = get_cheapshark_deals(game_query)
        ai_opinion = get_ai_analysis(game_query)
        
        # Lógica realista de tendencias
        news_count = len(news)
        is_on_fire = False
        
        if news_count >= 20:
            trend_status, trend_color, trend_score = "🔥 TENDENCIA GLOBAL", "danger", 95
            is_on_fire = True
        elif news_count >= 8:
            trend_status, trend_color, trend_score = "⚡ RELEVANTE", "warning", 65
        elif news_count >= 2:
            trend_status, trend_color, trend_score = "👀 ACTIVIDAD MODERADA", "info", 35
        else:
            trend_status, trend_color, trend_score = "❄️ POCO INTERÉS", "secondary", 10

        data = {
            'query': game_query,
            'news': news[:5], # Pasamos solo 5 a la vista
            'videos': videos,
            'prices': prices,
            'ai_opinion': ai_opinion,
            'trend': trend_status,
            'trend_color': trend_color,
            'trend_score': trend_score,
            'is_on_fire': is_on_fire
        }

    return render_template('index.html', data=data)

# --- RUTA API PARA SUGERENCIAS DE BÚSQUEDA (AUTOCOMPLETADO) ---
@app.route('/api/suggestions')
def get_suggestions():
    query = request.args.get('q', '')
    if len(query) < 2: # Solo buscar si hay al menos 2 letras
        return jsonify([])
        
    try:
        # Buscamos rápido en CheapShark (límite de 5 para que sea instantáneo)
        url = f"https://www.cheapshark.com/api/1.0/games?title={query}&limit=5"
        response = requests.get(url).json()
        
        # Extraemos solo los nombres y evitamos duplicados
        nombres = list(set([game['external'] for game in response]))
        return jsonify(nombres[:5])
    except Exception:
        return jsonify([])

# --- RUTA API PARA EL CHATBOT INTERACTIVO ---

@app.route('/api/chat', methods=['POST'])
def api_chat():
    data = request.get_json()
    game = data.get('game')
    user_message = data.get('message')
    
    if not client:
        return jsonify({'error': 'La IA no está configurada.'})
        
    # Prompt estricto que limita a la IA a hablar SOLO del juego buscado
    prompt = f"""
    Eres un crítico de videojuegos experto y sarcástico. 
    Actualmente estás analizando y debatiendo sobre el juego '{game}'. 
    El usuario te acaba de decir/preguntar: "{user_message}"
    
    Reglas estrictas:
    1. Responde de forma directa, sarcástica y COMPLETAMENTE EN ESPAÑOL.
    2. DEBES mantenerte en el tema del juego '{game}' o temas estrictamente relacionados con él. 
    3. Si el usuario intenta cambiar de tema radicalmente (ej. hablar de cocina, política o juegos que no tienen NADA que ver), insúltalo sutilmente por su falta de atención y recuérdale que te pagan por hablar de '{game}'.
    4. Sé conciso (1 o 2 párrafos máximo por respuesta).
    """
    
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        return jsonify({'response': response.text})
    except Exception as e:
        return jsonify({'error': str(e)})

if __name__ == '__main__':
    app.run(debug=True)