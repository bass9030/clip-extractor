import hashlib
import json
import os
from google import genai
from google.genai import types
import config
import subprocess
from datetime import datetime, timedelta
import argparse


def open_file(path):
    with open(path, "r", encoding='utf-8') as f:
        return f.read()
    
def get_string_md5(text):
    return hashlib.md5(text).hexdigest()

def get_file_md5(filepath):
    with open(filepath, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def extract_clip(srt):
    srt_file = open_file(srt)

    client = genai.Client(
        api_key=config.GEMINI_API_KEY,
    )

    model = "gemini-3.1-flash-lite"
    contents = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(text=srt_file),
            ],
        ),
    ]
    generate_content_config = types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(
            thinking_level="HIGH",
        ),
        safety_settings=[
            types.SafetySetting(
                category="HARM_CATEGORY_HARASSMENT",
                threshold="BLOCK_NONE",  # Block none
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_HATE_SPEECH",
                threshold="BLOCK_NONE",  # Block none
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
                threshold="BLOCK_NONE",  # Block none
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_DANGEROUS_CONTENT",
                threshold="BLOCK_NONE",  # Block none
            ),
        ],
        response_mime_type="application/json",
        response_schema=genai.types.Schema(
            type = genai.types.Type.OBJECT,
            required = ["segments"],
            properties = {
                "segments": genai.types.Schema(
                    type = genai.types.Type.ARRAY,
                    items = genai.types.Schema(
                        type = genai.types.Type.OBJECT,
                        required = ["start_time", "end_time", "content"],
                        properties = {
                            "start_time": genai.types.Schema(
                                type = genai.types.Type.STRING,
                            ),
                            "end_time": genai.types.Schema(
                                type = genai.types.Type.STRING,
                            ),
                            "content": genai.types.Schema(
                                type = genai.types.Type.STRING,
                            ),
                        },
                    ),
                ),
            },
        ),
        system_instruction=[
            types.Part.from_text(text=config.EXTRACT_CLIP_SYSTEM_INSTRUCTION),
        ],
    )

    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=generate_content_config,
    ).parsed["segments"]

    return response

def lossless_cut(start_str, end_str, video_path, margin=30):
    start_time = datetime.strptime(start_str, "%H:%M:%S,%f")
    start_time = start_time - timedelta(seconds=margin) 

    end_time = datetime.strptime(end_str, "%H:%M:%S,%f")
    end_time = end_time + timedelta(seconds=margin)


    cwd = os.path.dirname(video_path)
    filename = os.path.basename(video_path)
    output_path = os.path.join(cwd, os.path.splitext(filename)[0] + f"_{start_time.strftime('%H.%M.%S.%f')}~{end_time.strftime('%H.%M.%S.%f')}" + os.path.splitext(filename)[1])

    print(f"{start_time.strftime('%H:%M:%S.%f')} ~ {end_time.strftime('%H:%M:%S.%f')}")
    print(output_path)
    try:
        command = [
            'ffmpeg',
            '-ss', f"{start_time.strftime('%H:%M:%S.%f')}",
            '-to', f"{end_time.strftime('%H:%M:%S.%f')}",
            '-i', video_path,
            '-c', 'copy',
            '-y', output_path
        ]

        print(" ".join(command))
        subprocess.run(command, check=True)

        return output_path
    except subprocess.CalledProcessError as e:
        print(f"실패: {e}")
    
def cut_srt(start_str, end_str, srt_path, ori_srt_path, margin=30):
    start_time = datetime.strptime(start_str, "%H:%M:%S,%f")
    start_time = start_time - timedelta(seconds=margin) 

    end_time = datetime.strptime(end_str, "%H:%M:%S,%f")
    end_time = end_time + timedelta(seconds=margin)

    cwd = os.path.dirname(ori_srt_path)
    filename = os.path.basename(ori_srt_path)
    output_path = os.path.join(cwd, os.path.splitext(filename)[0] + f"_{start_time.strftime('%H.%M.%S.%f')}~{end_time.strftime('%H.%M.%S.%f')}" + os.path.splitext(filename)[1])
    
    with open(srt_path, "r", encoding="utf-8") as f:
        srt_groups = f.read().split("\n\n")

        start_idx = -1
        end_idx = -1

        base_time = start_time

        for (i, srt_group) in enumerate(srt_groups):
            srt_lines = srt_group.split('\n')
            if len(srt_lines) < 3:
                continue
            srt_start_str = srt_lines[1].split(" --> ")[0]
            srt_end_str = srt_lines[1].split(" --> ")[1]

            srt_start_time = datetime.strptime(srt_start_str, "%H:%M:%S,%f")
            srt_end_time = datetime.strptime(srt_end_str, "%H:%M:%S,%f")

            if(srt_start_time >= start_time) and start_idx == -1:
                start_idx = i
                # base_time = srt_start_time
            elif srt_end_time >= end_time and end_idx == -1:
                end_idx = i
                break
        
        with open(output_path, 'w', encoding="utf-8") as srt_f:
            for (i, srt_group) in enumerate(srt_groups[start_idx:end_idx+1]):
                srt_lines = srt_group.split('\n')
                srt_start_str = srt_lines[1].split(" --> ")[0]
                srt_end_str = srt_lines[1].split(" --> ")[1]

                srt_start_time = datetime.strptime(srt_start_str, "%H:%M:%S,%f")
                srt_end_time = datetime.strptime(srt_end_str, "%H:%M:%S,%f")

                srt_start_time = srt_start_time - timedelta(hours=base_time.hour, minutes=base_time.minute, seconds=base_time.second)
                srt_end_time = srt_end_time - timedelta(hours=base_time.hour, minutes=base_time.minute, seconds=base_time.second)
                
                srt_f.write(str(i + 1))
                srt_f.write("\n")
                srt_f.write(f"{srt_start_time.strftime('%H:%M:%S')};{srt_start_time.strftime('%f')[:3]} --> {srt_end_time.strftime('%H:%M:%S')};{srt_end_time.strftime('%f')[:3]}\n")
                srt_f.write("\n")
                srt_f.writelines(srt_lines[2:])
                srt_f.write('\n\n')
    
    return output_path

def translate_srt(srt_path, source='ja', target='ko'):
    srt_file = open_file(srt_path)

    hex_dig = get_file_md5(srt_path)
    cache_file = f"./cached/{hex_dig}.srt"

    if os.path.exists(cache_file):
        return cache_file

    client = genai.Client(
        api_key=config.GEMINI_API_KEY,
    )

    model = "gemini-3.1-flash-lite"
    contents = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(text=f"해당 {source} SRT 파일을 {target}로 번역"),
                types.Part.from_text(text=srt_file),
            ],
        ),
    ]
    generate_content_config = types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(
            thinking_level="MINIMAL",
        ),
        safety_settings=[
            types.SafetySetting(
                category="HARM_CATEGORY_HARASSMENT",
                threshold="BLOCK_NONE",  # Block none
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_HATE_SPEECH",
                threshold="BLOCK_NONE",  # Block none
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
                threshold="BLOCK_NONE",  # Block none
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_DANGEROUS_CONTENT",
                threshold="BLOCK_NONE",  # Block none
            ),
        ],
        system_instruction=[
            types.Part.from_text(text=config.TRANSLATE_SYSTEM_INSTRUCTION),
        ],
    )

    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=generate_content_config,
    ).text

    with open(cache_file, "w", encoding='utf-8') as f:
        f.write(response)

    return cache_file
            

if __name__ == "__main__":
    # TODO: 언젠가는 자막 생성도 자동으로 묶지 않을까??
    parser = argparse.ArgumentParser(
                    prog='main.py',
                    description='What the program does',
                    epilog='Text at the bottom of help')
    
    parser.add_argument('srtFile')
    parser.add_argument('-s', '--skip-translate', action='store_true')
    args = parser.parse_args()


    hex_dig = get_file_md5(args.srtFile)

    ori_srt_path = args.srtFile
    srt_path = args.srtFile
    
    if not args.skip_translate:
        print("자막 번역중...")
        srt_path = translate_srt(args.srtFile)


    cache_path = f"./cached/{hex_dig}.json"
    
    clip_num = 0
    clips = []

    
    while clip_num == 0:
        print("클립 하이라이트 생성중...")
        if not os.path.exists(cache_path):
            clips = extract_clip(srt_path)
            # 캐시 저장
            with open(cache_path, 'w', encoding='utf-8') as f:
                f.write(json.dumps(clips, ensure_ascii=False))
        else:
            print("캐시파일을 사용합니다.")
            clips = json.loads(open_file(cache_path))


        print("추출 및 번역할 클립을 선택하세요:")
        for (i, clip) in enumerate(clips):
            print(f"[{i+1}] {clip['content']}")
        print('[0] 클립 하이라이트 다시 생성하기')

        clip_num = int(input('> '))

        if clip_num == 0:
            os.remove(cache_path)

    print("클립 자르는중...")
    selected_clip = clips[clip_num - 1]

    video_path = os.path.join(os.path.dirname(ori_srt_path), os.path.basename(ori_srt_path).replace(".srt", ".mp4"))

    output_video_path = lossless_cut(selected_clip['start_time'], selected_clip['end_time'], video_path)

    print("자막 생성중...")
    output_srt_path = cut_srt(selected_clip['start_time'], selected_clip['end_time'], srt_path, ori_srt_path)

    # with open(output_srt_path, "w", encoding='utf-8') as f:
    #     f.write(translated_srt)

    print('완료')
    print(f"영상 경로: {output_video_path}")
    print(f"자막 경로: {output_srt_path}")