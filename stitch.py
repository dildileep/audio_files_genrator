import os
import re
import json
import logging

import boto3 as b3
import pydub as pd
import base64 as b64
import hashlib as hl
import argparse as ap
import collections as col

from datetime import datetime as dt

# here we set global constants and variables
DEBUG_LEVEL=os.environ.get('DEBUG_LEVEL') if os.environ.get('DEBUG_LEVEL') else logging.WARNING
LOGGER_NAME=os.environ.get('LOGGER_NAME') if os.environ.get('LOGGER_NAME') else 'default'
CLEAN_CHARACTERS="abcdefghijklmnopqrstuvwxyz1234567890 "
ALLOWED_AUDIO_FILE_EXTENSIONS=['.mp3','.wav']

# here we define custom classes or named tuples
LambdaOptions=col.namedtuple('LambdaOptions',['message','audios','output'])
FileInfo=col.namedtuple('FileInfo',['root','name','ext','fullpath','hash'])
StitchFile=col.namedtuple('StitchFile',['start','end','info'])

class Repo(object):
    def __init__(self,audios,output,files=[],log=logging):
        log.debug(f'initializing repo with audios path {audios} and output file path {output}')

        self.__audios=audios
        self.__output=output
        self.__files=files

    def output(self):
        return self.__output

    def files(self,log=logging):
        log.debug(f'getting self.__files in Repo with {len(self.__files)} total files')
        return self.__files

    def read(self,path,log=logging):
        raise('Not implemented')

    def write(self,data):
        raise('Not implemented')

    def make_segments(self,paths,log=logging):
        for path in paths:
            with self.read(path) as fs:
                log.debug(f'generating audio segment for {path}')
                segment=pd.AudioSegment(fs)

                log.debug(f'returning audio segment for {path}')
                yield segment

class BucketRepo(Repo):
    # YOUR CODE HERE
    # make this repo work with an AWS S3 bucket inside a lambda function
    # this repo will be called in the lambda_handler function
    pass

class LocalRepo(Repo):
    def __init__(self, audios, output, log=logging):
        log.debug(f'initializing local repo')

        log.debug(f'enumerating files...')
        self.__files=[f for f in self.load_files(audios)]
        log.debug(f'found {len(self.__files)} audio files in {audios} directory')
        super().__init__(audios=audios, output=output, files=self.__files, log=log)

    def load_files(self,dir,log=logging):
        for file in os.listdir(dir):
            fname,fext=os.path.splitext(file)
            fullpath=os.path.join(dir,file)
            log.debug(f'found file {fullpath} with extension {fext} in dir {dir} with name {fname}')
            
            if fext in ALLOWED_AUDIO_FILE_EXTENSIONS:
                with open(fullpath,'rb') as fs:
                    fhash=get_hash(fs.read())

                    result = FileInfo(dir,fname,fext,fullpath,fhash)
                    log.debug(f'processed file {result}')
                    yield result
            else:
                log.debug(f'rejecting {fullpath} since {fext} it\'s not one of {ALLOWED_AUDIO_FILE_EXTENSIONS}')
            
    def read(self,path,log=logging):
        log.debug(f'opening file stream for {path}')

        return open(path,'rb')
    
    def write(self,stitched,log=logging):
        output=Repo.output(self)
        log.debug(f'writing data to {output}')

        stitched.export(output)

        return True


# here we define helper functions
def get_hash(binary):
    return hl.md5(binary).hexdigest()

def cmd_options(log=logging):
    parser=ap.ArgumentParser('audio stitcher',usage='stitcher --message "hello, name" --audios ./audios --output ./hello_name.mp3')

    parser.add_argument('-m','--message',required=True)
    parser.add_argument('-a','--audios',required=True)
    parser.add_argument('-o','--output',required=True)

    return parser.parse_args()

def lmbd_options(event,log=logging):
    body=json.loads(event.get('body'))

    #message=body.message
    #audios=body.audios
    #output=body.output
    message = body['message']
    audios = body['audios']
    output = body['output']

    return LambdaOptions(message,audios,output)



# this is our main logic
def main(message, repo, log=logging):
    log.debug(f'Starting audio stitcher with message: {message} and output: {repo.output()}')

    files = repo.files()
    log.debug(f'Searching {len(files)} files to determine if message can be stitched')

    clean_message = re.sub(r'\s+', ' ', ''.join([c for c in message.lower() if c in CLEAN_CHARACTERS]))
    log.debug(f'Cleaned message: {clean_message}')

    stitch_files = []
    for file in files:
        found = re.search(file.name, clean_message)
        if found:
            log.debug(f'Matched "{file.name}" at position {found.start()}')
            stitch_files.append(StitchFile(found.start(), found.end(), file))

    if not stitch_files:
        log.warning("No audio segments found for the message.")
        return False

    log.debug(f'Found {len(stitch_files)} files to stitch')

    stitched = sum(repo.make_segments([f.info.fullpath for f in sorted(stitch_files, key=lambda f: (f.start, f.info.name))]))
    repo.write(stitched)

    return True

# def main(message,repo,log=logging):
    # #log.debug(f'starting audio stitcher with options: {ops}')
    # log.debug(f'starting audio stitcher with message: {message} and output: {repo.output()}")


    # files=repo.files()
    # log.debug(f'will search {len(files)} to determine if message can be stitched')
    # #clean_message=re.sub('\s+',' ',''.join([c for c in message.lower() if c in CLEAN_CHARACTERS]))
    # clean_message=re.sub(r'\s+',' ',''.join([c for c in message.lower() if c in CLEAN_CHARACTERS]))
    # log.debug(f'took {message} and cleaned it to {clean_message}')
    
    # stitch_files=[]
    # for file in files:
        # log.debug(f'looking for {file.name} in {clean_message}')
        # found=re.search(file.name,clean_message)

        # if found:
            # log.debug(f'found match for {file.name} in position {found.start()}')
            # stitch_files.append(StitchFile(found.start(),found.end(),file))

    # log.debug(f'found {len(stitch_files)} files to be used for the stitched audio {repo.output()}')
    # stiched=sum(repo.make_segments([f.info.fullpath for f in sorted(stitch_files,key=lambda f: f.start)]))

    # repo.write(stiched)

    # return True

# this is our lambda context handler
def lambda_handler(event,context):
    logging.basicConfig()
    logging.getLogger().setLevel(DEBUG_LEVEL)
    ops=lmbd_options(event,log=logging.getLogger(LOGGER_NAME))

    result = main(message=ops.message,repo=BucketRepo(audios=ops.audios,output=ops.output),log=logging.getLogger(LOGGER_NAME))

    return {"statusCode": 200, "body": result }

# this is our local context handler
if __name__=='__main__':
    logging.basicConfig()
    logging.getLogger().setLevel(DEBUG_LEVEL)
    ops=cmd_options(log=logging.getLogger(LOGGER_NAME))

    main(message=ops.message,repo=LocalRepo(audios=ops.audios,output=ops.output),log=logging.getLogger(LOGGER_NAME))