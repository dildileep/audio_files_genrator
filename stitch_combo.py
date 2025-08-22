import os
import re
import json
import logging

import boto3 as b3
from pydub import AudioSegment
from gtts import gTTS
import base64 as b64
import hashlib as hl
import argparse as ap
import collections as col

from datetime import datetime as dt

# Global constants
DEBUG_LEVEL = os.environ.get('DEBUG_LEVEL', logging.WARNING)
LOGGER_NAME = os.environ.get('LOGGER_NAME', 'default')
CLEAN_CHARACTERS = "abcdefghijklmnopqrstuvwxyz1234567890 "
ALLOWED_AUDIO_FILE_EXTENSIONS = ['.wav']

# Named Tuples
LambdaOptions = col.namedtuple('LambdaOptions', ['message', 'audios', 'output'])
FileInfo = col.namedtuple('FileInfo', ['root', 'name', 'ext', 'fullpath', 'hash'])
StitchFile = col.namedtuple('StitchFile', ['start', 'end', 'info'])

# Repo Interface
class Repo(object):
    def __init__(self, audios, output, files=[], log=logging):
        log.debug(f'Initializing repo with audios path {audios} and output file path {output}')
        self.__audios = audios
        self.__output = output
        self.__files = files

    def output(self):
        return self.__output

    def files(self, log=logging):
        log.debug(f'Getting self.__files in Repo with {len(self.__files)} total files')
        return self.__files

    def read(self, path, log=logging):
        raise NotImplementedError

    def write(self, data, log=logging):
        raise NotImplementedError

    def make_segments(self, paths, log=logging):
        for path in paths:
            with self.read(path) as fs:
                log.debug(f'Generating audio segment for {path}')
                segment = AudioSegment.from_file(fs)
                yield segment

# BucketRepo placeholder (if needed for Lambda S3 support)
class BucketRepo(Repo):
    pass  # Not implemented here

# LocalRepo with auto-generation of missing wavs using gTTS
class LocalRepo(Repo):
    def __init__(self, audios, output, log=logging):
        log.debug(f'Initializing local repo')
        self.log = log
        self.__audios = audios
        self.__output = output
        self.__files = list(self.load_files(audios))
        log.debug(f'Found {len(self.__files)} audio files in {audios} directory')
        super().__init__(audios=audios, output=output, files=self.__files, log=log)

    def load_files(self, dir, log=logging):
        for file in os.listdir(dir):
            fname, fext = os.path.splitext(file)
            fullpath = os.path.join(dir, file)
            log.debug(f'Found file {fullpath} with extension {fext}')

            if fext in ALLOWED_AUDIO_FILE_EXTENSIONS:
                with open(fullpath, 'rb') as fs:
                    fhash = get_hash(fs.read())
                    yield FileInfo(dir, fname, fext, fullpath, fhash)

    def read(self, path, log=logging):
        log.debug(f'Opening file stream for {path}')
        return open(path, 'rb')

    def write(self, stitched, log=logging):
        output = self.output()
        log.debug(f'Writing stitched audio to {output}')
        stitched.export(output, format="wav")
        return True

    def generate_and_add_audio(self, word):
        """Generate a .wav file for the given word using gTTS."""
        mp3_path = os.path.join(self.__audios, f"{word}.mp3")
        wav_path = os.path.join(self.__audios, f"{word}.wav")

        # Generate mp3 using gTTS
        tts = gTTS(text=word, lang='en')
        tts.save(mp3_path)
        audio = AudioSegment.from_mp3(mp3_path)
        audio.export(wav_path, format="wav")
        os.remove(mp3_path)

        # Reload the generated file into memory
        with open(wav_path, 'rb') as fs:
            fhash = get_hash(fs.read())
            fileinfo = FileInfo(self.__audios, word, '.wav', wav_path, fhash)
            self.files().append(fileinfo)
            self.log.debug(f'Generated and added audio for missing word: {word}')
            return fileinfo

# Utility functions
def get_hash(binary):
    return hl.md5(binary).hexdigest()

def cmd_options(log=logging):
    parser = ap.ArgumentParser(description='Audio Stitcher')
    parser.add_argument('-m', '--message', required=True)
    parser.add_argument('-a', '--audios', required=True)
    parser.add_argument('-o', '--output', required=True)
    return parser.parse_args()

def lmbd_options(event, log=logging):
    body = json.loads(event.get('body'))
    return LambdaOptions(message=body['message'], audios=body['audios'], output=body['output'])

# Core logic
def main(message, repo, log=logging):
    log.debug(f'Starting audio stitcher with message: {message} and output: {repo.output()}')
    files = repo.files()
    clean_message = re.sub(r'\s+', ' ', ''.join([c for c in message.lower() if c in CLEAN_CHARACTERS]))
    log.debug(f'Cleaned message: {clean_message}')

    stitch_files = []
    used_words = set()

    for word in clean_message.split():
        matched = False
        for file in files:
            if file.name == word:
                match_start = clean_message.find(word)
                stitch_files.append(StitchFile(match_start, match_start + len(word), file))
                used_words.add(word)
                matched = True
                break

        if not matched:
            log.info(f'Audio not found for "{word}", generating...')
            new_file = repo.generate_and_add_audio(word)
            match_start = clean_message.find(word)
            stitch_files.append(StitchFile(match_start, match_start + len(word), new_file))

    if not stitch_files:
        log.warning("No audio segments found or generated for the message.")
        return False

    stitch_files.sort(key=lambda f: (f.start, f.info.name))
    stitched = sum(repo.make_segments([f.info.fullpath for f in stitch_files]))
    repo.write(stitched)
    return True

# Lambda handler
def lambda_handler(event, context):
    logging.basicConfig()
    logging.getLogger().setLevel(DEBUG_LEVEL)
    ops = lmbd_options(event, log=logging.getLogger(LOGGER_NAME))
    result = main(message=ops.message, repo=BucketRepo(audios=ops.audios, output=ops.output), log=logging.getLogger(LOGGER_NAME))
    return {"statusCode": 200, "body": result}

# Local run
if __name__ == '__main__':
    logging.basicConfig()
    logging.getLogger().setLevel(DEBUG_LEVEL)
    ops = cmd_options(log=logging.getLogger(LOGGER_NAME))
    main(message=ops.message, repo=LocalRepo(audios=ops.audios, output=ops.output), log=logging.getLogger(LOGGER_NAME))
