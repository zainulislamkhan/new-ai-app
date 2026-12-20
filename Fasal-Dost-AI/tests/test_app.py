"""Offline regression suite. External network calls are mocked intentionally."""
import io
import json
import unittest
from unittest.mock import patch, Mock
from PIL import Image
from streamlit.testing.v1 import AppTest
from agents import vision_agent, weather_agent, treatment_agent
from config import DISEASE_KEYS_BY_CROP
from utils.image_utils import validate_image, image_bytes_to_base64


def photo(size=(480,480), fmt='JPEG'):
    obj=io.BytesIO(); Image.new('RGB',size,(25,110,40)).save(obj,fmt); return obj.getvalue()


def ui(at):
    return '\n'.join(x.value for x in at.get('html'))


def upload(at, data=None):
    return at.get('file_uploader')[0].upload('leaf.jpg', data if data is not None else photo(), 'image/jpeg').run()


class LocalTests(unittest.TestCase):
    def test_cards_cover_supported_keys(self):
        with open('data/treatment_cards.json',encoding='utf-8') as file:
            cards=json.load(file)
        for keys in DISEASE_KEYS_BY_CROP.values():
            for k in keys:
                self.assertIn(k,cards)
                self.assertTrue(cards[k]['steps_en'] and cards[k]['steps_ur'])
                self.assertFalse(cards[k].get('cost_source'))

    def test_image_validation(self):
        for fmt in ('JPEG','PNG','WEBP'):
            error,preview=validate_image(photo(fmt=fmt)); self.assertFalse(error);self.assertTrue(preview)
        self.assertTrue(validate_image(b'invalid')[0]);self.assertTrue(validate_image(photo((32,32)))[0]);self.assertTrue(validate_image(b'x'*(12*1024*1024+1))[0])
        b64,error=image_bytes_to_base64(photo());self.assertTrue(b64);self.assertFalse(error)

    def test_groq_first_and_fallback(self):
        response=Mock(status_code=200);response.json.return_value={'choices':[{'message':{'content':'{"disease_key":"wheat_rust","confidence":82}'}}]}
        with patch.object(vision_agent,'get_secret',side_effect=lambda k: 'dummy' if k=='GROQ_API_KEY' else ''), patch.object(vision_agent.requests,'post',return_value=response) as call:
            result=vision_agent.analyze_image(photo(),'Wheat'); self.assertEqual(result['disease_key'],'wheat_rust');self.assertEqual(result['calls']['groq_calls'],1);self.assertIn('groq.com',call.call_args.args[0])
        rf=Mock(status_code=200);rf.json.return_value={'predictions':[{'class':'rust','confidence':.86}]}
        with patch.object(vision_agent,'get_secret',side_effect=lambda k: 'dummy' if k in ('GROQ_API_KEY','ROBOFLOW_API_KEY') else ''), patch.object(vision_agent.requests,'post',side_effect=[Mock(status_code=503),rf]):
            result=vision_agent.analyze_image(photo(),'Wheat');self.assertEqual(result['confidence'],86);self.assertEqual(result['calls']['roboflow_calls'],1)

    def test_uncertain_and_unknown_gate(self):
        for disease,score in [('wheat_rust',1),('unknown_disease',99),('tomato_healthy',99)]:
            response=Mock(status_code=200);response.json.return_value={'choices':[{'message':{'content':json.dumps({'disease_key':disease,'confidence':score})}}]}
            with patch.object(vision_agent,'get_secret',side_effect=lambda k: 'dummy' if k=='GROQ_API_KEY' else ''),patch.object(vision_agent.requests,'post',return_value=response):
                r=vision_agent.analyze_image(photo(),'Wheat');self.assertTrue(r['needs_clearer_photo']);self.assertFalse(r['is_healthy'])

    def test_weather_rain_and_unavailable(self):
        for p,mm,flag in [(70,0,True),(10,3,True),(10,0,False)]:
            with patch.object(weather_agent,'_fetch_forecast',return_value={'rain_probability':p,'rain_mm':mm}):
                self.assertEqual(weather_agent.get_weather_advice(30,70)['rain_tomorrow'],flag)
        with patch.object(weather_agent,'_fetch_forecast',side_effect=RuntimeError):
            r=weather_agent.get_weather_advice(30,70);self.assertTrue(r['weather_unavailable']);self.assertIsNone(r['rain_probability'])

    def test_weather_null_is_not_zero(self):
        weather_agent._fetch_forecast.clear()
        response=Mock();response.json.return_value={'daily':{'precipitation_probability_max':[0,None],'precipitation_sum':[0,None]}}
        with patch.object(weather_agent.requests,'get',return_value=response):
            self.assertTrue(weather_agent.get_weather_advice(30.1234,70.1234)['weather_unavailable'])


class StreamlitTests(unittest.TestCase):
    def start(self):
        at=AppTest.from_file('../main.py',default_timeout=15).run();self.assertFalse(at.exception);return at

    def test_demo_cases_and_language_no_network(self):
        with patch.object(vision_agent.requests,'post',side_effect=AssertionError('unexpected API')) as post, patch.object(weather_agent.requests,'get',side_effect=AssertionError('unexpected weather')) as get:
            at=self.start()
            for ident,expected in [('wheat_yellow_rust','Wheat Rust'),('tomato_early_blight','Tomato Early Blight'),('healthy_leaf','No spray recommended')]:
                at.selectbox(key='fd_mode_selector').set_value(ident).run()
                at.button(key='fd_analyze_button').click().run();self.assertFalse(at.exception);self.assertIn(expected,ui(at))
                if ident=='healthy_leaf':self.assertNotIn('Rain chance',ui(at))
            at.radio(key='fd_language').set_value('Roman Urdu').run();self.assertFalse(at.exception);self.assertIn('Fasal sehatmand',ui(at));self.assertEqual(at.selectbox(key='fd_mode_selector').value,'healthy_leaf')
            stats=at.session_state['stats'];self.assertEqual(sum(stats[k] for k in ('groq_calls','roboflow_calls','openrouter_calls')),0);post.assert_not_called();get.assert_not_called()

    def test_upload_select_custom_location_and_stale(self):
        at=self.start();self.assertTrue(at.button(key='fd_analyze_button').disabled)
        upload(at,b'not an image');self.assertTrue(at.error);self.assertTrue(at.button(key='fd_analyze_button').disabled)
        upload(at);self.assertFalse(at.button(key='fd_analyze_button').disabled)
        at.radio(key='fd_crop').set_value('Tomato').run();at.radio(key='fd_location_mode').set_value('coords').run()
        at.number_input(key='fd_lat').set_value(34.25).run();at.number_input(key='fd_lon').set_value(71.55).run();at.text_input(key='fd_place').set_value('Test farm').run()
        at.toggle(key='fd_llm_polish').set_value(False).run()
        response=Mock(status_code=200);response.json.return_value={'choices':[{'message':{'content':'{"disease_key":"tomato_early_blight","confidence":85}'}}]}
        with patch.object(vision_agent,'get_secret',side_effect=lambda k: 'dummy' if k=='GROQ_API_KEY' else ''),patch.object(vision_agent.requests,'post',return_value=response) as post,patch.object(weather_agent,'_fetch_forecast',return_value={'rain_probability':75,'rain_mm':4.0}) as forecast:
            at.button(key='fd_analyze_button').click().run();self.assertFalse(at.exception);self.assertIn('Rain risk',ui(at));self.assertEqual(at.session_state['last_result']['city'],'Test farm');forecast.assert_called_once_with(34.25,71.55)
            at.radio(key='fd_language').set_value('Roman Urdu').run();self.assertIn('Tamatar ka Early Blight',ui(at));self.assertEqual(post.call_count,1);forecast.assert_called_once()
            at.number_input(key='fd_lat').set_value(35.).run();self.assertNotIn('fd-title">Tamatar ka Early Blight',ui(at));self.assertTrue(at.info)

    def test_failed_vision_skips_weather(self):
        at=self.start();upload(at)
        with patch.object(vision_agent,'get_secret',return_value=''),patch.object(weather_agent.requests,'get') as get:
            at.button(key='fd_analyze_button').click().run();self.assertFalse(at.exception);self.assertTrue(at.error);self.assertEqual(at.session_state['last_steps'][0]['status'],'error');self.assertEqual(at.session_state['last_steps'][1]['status'],'skipped');get.assert_not_called()

    def test_offline_weather_and_healthy(self):
        at=self.start();upload(at);at.toggle(key='fd_llm_polish').set_value(False).run()
        response=Mock(status_code=200)
        with patch.object(vision_agent,'get_secret',side_effect=lambda k: 'dummy' if k=='GROQ_API_KEY' else ''),patch.object(vision_agent.requests,'post',return_value=response),patch.object(weather_agent,'_fetch_forecast',side_effect=RuntimeError) as forecast:
            response.json.return_value={'choices':[{'message':{'content':'{"disease_key":"wheat_rust","confidence":80}'}}]}
            at.button(key='fd_analyze_button').click().run();self.assertFalse(at.exception);self.assertIn('Forecast unavailable',ui(at));self.assertIsNone(at.session_state['last_result']['rain_probability']);self.assertEqual(at.session_state['last_steps'][1]['status'],'fallback')
            response.json.return_value={'choices':[{'message':{'content':'{"disease_key":"wheat_healthy","confidence":90}'}}]}
            at.button(key='fd_analyze_button').click().run();self.assertFalse(at.exception);self.assertIn('No spray recommended',ui(at));self.assertEqual(forecast.call_count,1)

    def test_polish_toggle_does_not_recall_vision_or_weather(self):
        at=self.start();upload(at)
        response=Mock(status_code=200);response.json.return_value={'choices':[{'message':{'content':'{"disease_key":"wheat_rust","confidence":84}'}}]}
        polished='{"steps":["Inspect the crop carefully.","Ask an agriculture officer for confirmation."],"spray_advice":"Confirm treatment first."}'
        with patch.object(vision_agent,'get_secret',side_effect=lambda k: 'dummy' if k=='GROQ_API_KEY' else ''),patch.object(vision_agent.requests,'post',return_value=response) as post,patch.object(weather_agent,'_fetch_forecast',return_value={'rain_probability':5,'rain_mm':0}) as forecast,patch.object(treatment_agent,'get_secret',side_effect=lambda k:'dummy' if k=='GROQ_API_KEY' else ''),patch.object(treatment_agent,'_call_llm',return_value=polished) as llm:
            at.button(key='fd_analyze_button').click().run();self.assertFalse(at.exception);self.assertIn('Inspect the crop carefully.',ui(at));self.assertEqual(llm.call_count,1)
            at.toggle(key='fd_llm_polish').set_value(False).run();self.assertNotIn('Inspect the crop carefully.',ui(at))
            at.toggle(key='fd_llm_polish').set_value(True).run();self.assertIn('Inspect the crop carefully.',ui(at));self.assertEqual(llm.call_count,1);post.assert_called_once();forecast.assert_called_once()

    def test_invalid_coordinates_disables_analysis(self):
        at=self.start();upload(at);at.radio(key='fd_location_mode').set_value('coords').run();at.number_input(key='fd_lat').set_value(0.).run();self.assertTrue(at.button(key='fd_analyze_button').disabled)


if __name__=='__main__': unittest.main()
