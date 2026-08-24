import time

from .main import main


def run():
    start_time = time.time()
    zoom = 18
    main([110.7, 111.1, 32.2, 32.5], zoom,
         f'data/孤山_z{zoom}.tif', server='Google')
    print(f'lasted a total of {time.time() - start_time:.2f} seconds')


if __name__ == '__main__':
    run()
